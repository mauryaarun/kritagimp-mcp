"""KritaGIMP MCP Server — create images with GIMP or Krita from prompts.

One unified MCP server exposing both backends:
  - GIMP tools (unprefixed: create_canvas, inspect_canvas, ...)
    talk to bridges/gimp/gimp_mcp_bridge.py on port 9877.
  - Krita tools (krita_*: krita_create_canvas, krita_inspect_canvas, ...)
    talk to bridges/krita/ on port 9878.

Autostart (default on): if a tool call finds no bridge listening, this
server launches the app with its bridge plug-in started, waits for it to
listen, and retries the call. Disable per backend with
GIMP_MCP_AUTOSTART=0 / KRITA_MCP_AUTOSTART=0. The plug-ins must be
installed (./install.sh). See README.md.

Display modes (per backend, *_MCP_MODE=auto|gui|headless; default headless):
  - headless (default): GIMP runs in true console mode (gimp -i, no
    display); Krita runs on a private Xvfb (its offscreen platform is
    not viable on Krita 5.3) so no window appears on the user's display.
  - gui: always GUI (on $DISPLAY, or a private Xvfb when unset).
  - auto: GUI on $DISPLAY when set, else a private Xvfb.

Render defaults: KRITAGIMP_RENDER_MODE (raster|vector, default raster),
overridable per backend with GIMP_RENDER_MODE / KRITA_RENDER_MODE.
Raster (brush/pixel painting) is the default for image creation;
vector (flat shape fills) stays available via the fill_* tools.

Env (GIMP): GIMP_MCP_HOST (127.0.0.1), GIMP_MCP_PORT (9877),
GIMP_MCP_TIMEOUT (seconds, 120), GIMP_MCP_AUTOSTART (1),
GIMP_MCP_AUTOSTART_TIMEOUT (seconds, 60), GIMP_MCP_GIMP_BIN (gimp),
GIMP_MCP_MODE (headless), GIMP_RENDER_MODE (inherits KRITAGIMP_RENDER_MODE).
Env (Krita): KRITA_MCP_HOST (127.0.0.1), KRITA_MCP_PORT (9878),
KRITA_MCP_AUTOSTART (1), KRITA_MCP_BIN (krita), KRITA_MCP_MODE (headless),
KRITA_RENDER_MODE (inherits KRITAGIMP_RENDER_MODE).
Ports must match the bridges'.

Protocol: 4-byte big-endian length prefix + UTF-8 JSON, one request per
connection (implemented in bridges/gimp/ and bridges/krita/).
"""
import base64
import json
import logging
import math
import os
import re
import shutil
import socket
import struct
import subprocess
import threading
import time

log = logging.getLogger("kritagimp-mcp-server")

try:
    from mcp.server.fastmcp import FastMCP
except ImportError:  # mcp >= 2 renamed FastMCP to MCPServer (same tool/run API)
    from mcp.server.mcpserver import MCPServer as FastMCP
from mcp.types import ImageContent

mcp = FastMCP(
    "kritagimp-mcp",
    instructions=(
        "Drive the user's open GIMP 3 and/or Krita session (krita_* tools mirror the GIMP ones; backends_status reports both). "
        "Defaults: headless display and raster rendering — prefer brush strokes (paint_strokes / krita_paint_strokes) for imagery unless the user asks for vector/flat shapes (fill_* tools) or a visible GUI; both options remain available. Defaults resolve to the active "
        "(focused) image and the selected layer when image_id/layer_id are "
        "omitted. Call list_images to see open images and ids, analyse_image "
        "to measure colours/selection, and inspect_canvas/inspect_region to "
        "visually verify results before exporting."
    ),
)

GIMP_HOST = os.environ.get("GIMP_MCP_HOST", "127.0.0.1")
GIMP_PORT = int(os.environ.get("GIMP_MCP_PORT", "9877"))
TIMEOUT = float(os.environ.get("GIMP_MCP_TIMEOUT", "120"))
MAX_PAYLOAD = 64 * 1024 * 1024
_HEADER = struct.Struct(">I")
_MAX_DIM = 16384
_LAYER_MODES = {
    "NORMAL_LEGACY", "DISSOLVE", "BEHIND_LEGACY", "MULTIPLY_LEGACY", "SCREEN_LEGACY",
    "OVERLAY_LEGACY", "DIFFERENCE_LEGACY", "ADDITION_LEGACY", "SUBTRACT_LEGACY",
    "DARKEN_ONLY_LEGACY", "LIGHTEN_ONLY_LEGACY", "HSV_HUE_LEGACY", "HSV_SATURATION_LEGACY",
    "HSL_COLOR_LEGACY", "HSV_VALUE_LEGACY", "DIVIDE_LEGACY", "DODGE_LEGACY", "BURN_LEGACY",
    "HARDLIGHT_LEGACY", "SOFTLIGHT_LEGACY", "GRAIN_EXTRACT_LEGACY", "GRAIN_MERGE_LEGACY",
    "COLOR_ERASE_LEGACY", "OVERLAY", "LCH_HUE", "LCH_CHROMA", "LCH_COLOR", "LCH_LIGHTNESS",
    "NORMAL", "BEHIND", "MULTIPLY", "SCREEN", "DIFFERENCE", "ADDITION", "SUBTRACT",
    "DARKEN_ONLY", "LIGHTEN_ONLY", "HSV_HUE", "HSV_SATURATION", "HSL_COLOR", "HSV_VALUE",
    "DIVIDE", "DODGE", "BURN", "HARDLIGHT", "SOFTLIGHT", "GRAIN_EXTRACT", "GRAIN_MERGE",
    "COLOR_ERASE", "ERASE", "MERGE", "SPLIT", "PASS_THROUGH", "REPLACE", "OVERWRITE",
    "VIVID_LIGHT", "PIN_LIGHT", "LINEAR_LIGHT", "HARD_MIX", "EXCLUSION", "LINEAR_BURN",
    "LUMA_DARKEN_ONLY", "LUMA_LIGHTEN_ONLY", "LUMINANCE",
}


def _env_bool(name, default=True):
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() not in ("0", "false", "no", "off", "")


def _normalize_mode(value):
    """Normalize a *_MCP_MODE value to auto|gui|headless.

    Unset or invalid values fall back to the default: headless.
    Explicit auto/gui remain available when the user asks for a GUI.
    """
    if value is None:
        return "headless"
    v = str(value).strip().lower()
    aliases = {
        "auto": "auto", "gui": "gui", "display": "gui",
        "headless": "headless", "console": "headless", "batch": "headless",
    }
    if v in aliases:
        return aliases[v]
    log.warning("invalid MCP mode %r, falling back to headless (default)", value)
    return "headless"


def _normalize_render_mode(value):
    """Normalize a render-mode value to raster|vector (invalid -> raster, the default)."""
    if value is None:
        return "raster"
    v = str(value).strip().lower()
    aliases = {
        "raster": "raster", "pixel": "raster", "brush": "raster",
        "vector": "vector", "flat": "vector", "shape": "vector", "shapes": "vector",
    }
    if v in aliases:
        return aliases[v]
    log.warning("invalid render mode %r, falling back to raster (default)", value)
    return "raster"


AUTOSTART = _env_bool("GIMP_MCP_AUTOSTART", default=True)
AUTOSTART_TIMEOUT = float(os.environ.get("GIMP_MCP_AUTOSTART_TIMEOUT", "60"))
GIMP_BIN = os.environ.get("GIMP_MCP_GIMP_BIN", "gimp")
GIMP_MODE = _normalize_mode(os.environ.get("GIMP_MCP_MODE"))
_AUTOSTART_PIDFILE = "/tmp/gimp_mcp_autostart.json"
_autostart_lock = threading.Lock()
_autostart_proc = None

KRITA_HOST = os.environ.get("KRITA_MCP_HOST", "127.0.0.1")
KRITA_PORT = int(os.environ.get("KRITA_MCP_PORT", "9878"))
KRITA_AUTOSTART = _env_bool("KRITA_MCP_AUTOSTART", default=True)
KRITA_BIN = os.environ.get("KRITA_MCP_BIN", "krita")
KRITA_MODE = _normalize_mode(os.environ.get("KRITA_MCP_MODE"))

# Render defaults: raster (brush/pixel painting) unless explicitly set to
# vector. Per-backend env wins over the global KRITAGIMP_RENDER_MODE.
DEFAULT_RENDER_MODE = _normalize_render_mode(os.environ.get("KRITAGIMP_RENDER_MODE"))
GIMP_RENDER_MODE = _normalize_render_mode(
    os.environ.get("GIMP_RENDER_MODE", DEFAULT_RENDER_MODE)
)
KRITA_RENDER_MODE = _normalize_render_mode(
    os.environ.get("KRITA_RENDER_MODE", DEFAULT_RENDER_MODE)
)
_KRITA_PIDFILE = "/tmp/krita_mcp_autostart.json"
_krita_autostart_proc = None


class GimpBridgeError(RuntimeError):
    pass


BridgeError = GimpBridgeError


def _recv_exact(sock, n):
    chunks = []
    remaining = n
    while remaining:
        chunk = sock.recv(min(65536, remaining))
        if not chunk:
            raise GimpBridgeError("GIMP bridge closed the connection mid-response")
        chunks.append(chunk)
        remaining -= len(chunk)
    return b"".join(chunks)


def _send_once(body: bytes, host=None, port=None) -> dict:
    sock = socket.create_connection(
        (host or GIMP_HOST, port or GIMP_PORT), timeout=TIMEOUT
    )
    with sock:
        sock.settimeout(TIMEOUT)
        sock.sendall(_HEADER.pack(len(body)) + body)
        (length,) = _HEADER.unpack(_recv_exact(sock, _HEADER.size))
        if length > MAX_PAYLOAD:
            raise GimpBridgeError(f"Response too large: {length} bytes")
        return json.loads(_recv_exact(sock, length).decode("utf-8"))


def _bridge_port_open(host=None, port=None) -> bool:
    try:
        with socket.create_connection(
            (host or GIMP_HOST, port or GIMP_PORT), timeout=1
        ):
            return True
    except OSError:
        return False


def _pid_alive(pid) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True  # exists, owned by another user
    except (TypeError, ValueError):
        return False
    try:
        with open(f"/proc/{pid}/stat") as f:
            state = f.read().rsplit(") ", 1)[-1].split()[0]
        return state != "Z"  # zombie = dead, awaiting reap
    except OSError:
        return True


def _child_env(display):
    env = dict(os.environ)
    # GIMP launches plug-ins via `env python3`; a venv python without
    # PyGObject must not shadow the system python3 that has gi.
    env.pop("VIRTUAL_ENV", None)
    env["PATH"] = os.pathsep.join(
        ["/usr/local/sbin", "/usr/local/bin", "/usr/sbin", "/usr/bin", "/sbin", "/bin", env.get("PATH", "")]
    )
    if display:
        env["DISPLAY"] = display
    else:
        env.pop("DISPLAY", None)
    return env


def _free_display():
    for n in range(99, 89, -1):
        if not os.path.exists(f"/tmp/.X{n}-lock") and not os.path.exists(f"/tmp/.X11-unix/X{n}"):
            return f":{n}"
    return None


def _launch_app(binary, args, pidfile, log_path, pid_key, label, extra_env=None,
                display_mode="gui", headless_needs_display=True):
    """Start `binary` detached; return Popen.

    display_mode="gui": use $DISPLAY, else spawn a private Xvfb.
    display_mode="headless": if headless_needs_display, always spawn a
    private Xvfb (invisible GUI); otherwise run truly displayless
    (no DISPLAY in the child env, no Xvfb).
    """
    logf = open(log_path, "ab")
    xvfb_proc = None
    display = None
    if display_mode == "headless" and not headless_needs_display:
        display = None  # truly displayless (GIMP console mode)
    elif display_mode == "headless":
        display = _free_display()  # private display, user sees nothing
        if display is None or shutil.which("Xvfb") is None:
            raise GimpBridgeError(
                f"Cannot autostart {label} headless: no free Xvfb display available. "
                f"Install xvfb, or start {label} manually."
            )
    else:
        display = os.environ.get("DISPLAY") or None
        if not display:
            display = _free_display()
            if display is None or shutil.which("Xvfb") is None:
                raise GimpBridgeError(
                    f"Cannot autostart {label}: no DISPLAY set and no free Xvfb display. "
                    f"Set DISPLAY, or start {label} manually."
                )
    if display_mode != "headless" or headless_needs_display:
        if xvfb_proc is None and display and not os.environ.get("DISPLAY") or display_mode == "headless":
            xvfb_proc = subprocess.Popen(
                ["Xvfb", display, "-screen", "0", "1280x800x24"],
                stdout=logf, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                env=_child_env(None), start_new_session=True,
            )
            log.info("autostart: Xvfb on %s (pid %s)", display, xvfb_proc.pid)
    env = _child_env(display)
    if extra_env:
        env.update(extra_env)
    bin_path = shutil.which(binary, path=env["PATH"]) or binary
    proc = subprocess.Popen(
        [bin_path, *args],
        stdout=logf, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
        env=env, start_new_session=True,
    )
    log.info("autostart: launched %s as %s (pid %s) mode=%s DISPLAY=%s, log %s",
             bin_path, label, proc.pid, display_mode, display, log_path)
    try:
        with open(pidfile, "w") as f:
            json.dump({pid_key: proc.pid,
                       "xvfb_pid": xvfb_proc.pid if xvfb_proc else None,
                       "mode": display_mode,
                       "display": display}, f)
    except OSError:
        pass
    return proc


def _effective_mode(configured):
    return "gui" if configured == "auto" else configured


def _launch_gimp():
    """Start GIMP detached with the MCP bridge plug-in started; return Popen."""
    mode = _effective_mode(GIMP_MODE)
    if mode == "headless":
        # True console mode: bridge listens without any display (probed live).
        args = ["-i", "--batch-interpreter=plug-in-script-fu-eval",
                "-b", "(plug-in-mcp-server RUN-NONINTERACTIVE)"]
        return _launch_app(
            GIMP_BIN, args,
            _AUTOSTART_PIDFILE, "/tmp/gimp_mcp_gimp.log", "gimp_pid", "GIMP",
            display_mode="headless", headless_needs_display=False,
        )
    return _launch_app(
        GIMP_BIN,
        ["--batch-interpreter=plug-in-script-fu-eval",
         "-b", "(plug-in-mcp-server RUN-NONINTERACTIVE)"],
        _AUTOSTART_PIDFILE, "/tmp/gimp_mcp_gimp.log", "gimp_pid", "GIMP",
        display_mode="gui",
    )


def _launch_krita():
    """Start Krita detached (its MCP plug-in auto-starts the bridge on load)."""
    extra_env = None
    # Krita 5.3's embedded Python expects PyQt5 from the system dist-packages,
    # which is not always on its PYTHONPATH ("Python cannot find the Qt5
    # bindings" otherwise, and every Python plug-in fails to load).
    if os.path.isdir("/usr/lib/python3/dist-packages/PyQt5"):
        existing = os.environ.get("PYTHONPATH", "")
        extra_env = {
            "PYTHONPATH": "/usr/lib/python3/dist-packages"
            + (os.pathsep + existing if existing else "")
        }
    # Krita's offscreen platform crashes on 5.3 here, so headless still
    # gets a private Xvfb (invisible to the user, no window on $DISPLAY).
    return _launch_app(
        KRITA_BIN, ["--nosplash"],
        _KRITA_PIDFILE, "/tmp/krita_mcp_krita.log", "krita_pid", "Krita",
        extra_env=extra_env,
        display_mode=_effective_mode(KRITA_MODE), headless_needs_display=True,
    )


def _wait_for_bridge(proc, host=None, port=None) -> bool:
    """Poll until the bridge listens; a short grace covers the app's
    single-instance forwarding (launcher exits, running instance starts it)."""
    deadline = time.monotonic() + AUTOSTART_TIMEOUT
    exit_deadline = None
    while time.monotonic() < deadline:
        if _bridge_port_open(host, port):
            return True
        if proc is not None and proc.poll() is not None:
            if exit_deadline is None:
                exit_deadline = time.monotonic() + 5
            elif time.monotonic() > exit_deadline:
                return False
        time.sleep(0.5)
    return _bridge_port_open(host, port)


def _backend_cfg(backend):
    if backend == "krita":
        return {
            "host": KRITA_HOST, "port": KRITA_PORT, "autostart": KRITA_AUTOSTART,
            "launch": _launch_krita, "pidfile": _KRITA_PIDFILE,
            "pid_key": "krita_pid", "label": "Krita",
            "proc_var": "_krita_autostart_proc",
            "log_path": "/tmp/krita_mcp_krita.log",
            "bridge_log": "/tmp/krita_mcp_bridge.log",
            "manual_hint": (
                "start Krita with the MCP plug-in installed/enabled "
                "(./install_bridge.sh; it auto-starts on launch), or set KRITA_MCP_AUTOSTART=1"
            ),
        }
    return {
        "host": GIMP_HOST, "port": GIMP_PORT, "autostart": AUTOSTART,
        "launch": _launch_gimp, "pidfile": _AUTOSTART_PIDFILE,
        "pid_key": "gimp_pid", "label": "GIMP",
        "proc_var": "_autostart_proc",
        "log_path": "/tmp/gimp_mcp_gimp.log",
        "bridge_log": "/tmp/gimp_mcp_bridge.log",
        "manual_hint": (
            "start GIMP and run Tools > MCP > Start MCP Socket Server, "
            "or enable autostart (GIMP_MCP_AUTOSTART=1)"
        ),
    }


def _read_pidfile(path=None):
    try:
        with open(path or _AUTOSTART_PIDFILE) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _ensure_bridge(backend="gimp") -> bool:
    """Autostart the backend app+bridge if needed; True when its port accepts."""
    cfg = _backend_cfg(backend)
    host, port = cfg["host"], cfg["port"]
    if _bridge_port_open(host, port) or not cfg["autostart"]:
        return _bridge_port_open(host, port)
    with _autostart_lock:
        if _bridge_port_open(host, port):
            return True
        proc = globals().get(cfg["proc_var"])
        if proc is not None and proc.poll() is not None:
            # Remembered app process has exited (killed/crashed/closed);
            # forget it and fall through to a fresh launch.
            log.info("autostart: previous %s exited (rc=%s), relaunching", cfg["label"], proc.poll())
            proc = None
            globals()[cfg["proc_var"]] = None
        if proc is None:
            recorded = _read_pidfile(cfg["pidfile"])
            if recorded and _pid_alive(recorded.get(cfg["pid_key"])):
                proc = None  # previous autostart still coming up; just wait
                log.info("autostart: %s pid %s already starting, waiting",
                         cfg["label"], recorded.get(cfg["pid_key"]))
            else:
                proc = cfg["launch"]()
                globals()[cfg["proc_var"]] = proc
        started = _wait_for_bridge(proc, host, port)
        if not started and proc is not None:
            # Process is alive but its bridge never came up (e.g. bind
            # conflict at load). Kill it so the next call relaunches fresh
            # instead of waiting on a bridgeless zombie every time.
            kill = getattr(proc, "kill", None)
            if kill is not None:
                try:
                    kill()
                except Exception:
                    pass
            globals()[cfg["proc_var"]] = None
        return started


def _send_to(payload: dict, backend: str) -> dict:
    cfg = _backend_cfg(backend)
    host, port, label = cfg["host"], cfg["port"], cfg["label"]
    body = json.dumps(payload).encode("utf-8")
    if len(body) > MAX_PAYLOAD:
        raise GimpBridgeError(f"Payload too large: {len(body)} bytes")
    try:
        return _send_once(body, host, port)
    except ConnectionRefusedError as e:
        if not cfg["autostart"]:
            raise GimpBridgeError(
                f"Cannot connect to {label} bridge at {host}:{port} ({e}). "
                f"Autostart is disabled; {cfg['manual_hint']}."
            ) from e
        log.info("%s bridge not reachable at %s:%s, autostarting %s", label, host, port, label)
        try:
            started = _ensure_bridge(backend)
        except GimpBridgeError:
            raise
        except Exception as autostart_error:
            raise GimpBridgeError(
                f"Cannot connect to {label} bridge at {host}:{port} ({e}) and "
                f"autostart failed: {autostart_error}"
            ) from autostart_error
        if not started:
            raise GimpBridgeError(
                f"Autostarted {label} but the bridge did not listen on {host}:{port} "
                f"within {AUTOSTART_TIMEOUT:.0f}s. Check {cfg['log_path']} and "
                f"{cfg['bridge_log']}; is the plug-in installed (./install_bridge.sh)?"
            ) from e
        return _send_once(body, host, port)
    except OSError as e:
        raise GimpBridgeError(
            f"Cannot connect to {label} bridge at {host}:{port} ({e}). "
            f"Is {label} running with its MCP bridge started?"
        ) from e


def send_to_gimp(payload: dict) -> dict:
    return _send_to(payload, "gimp")


def send_to_krita(payload: dict) -> dict:
    return _send_to(payload, "krita")


def _call(payload: dict, backend: str = "gimp") -> dict:
    """Send to a backend bridge; return an error dict instead of raising."""
    try:
        return _send_to(payload, backend)
    except Exception as e:  # connection, timeout, malformed reply
        return {"status": "error", "error": str(e)}


def _exec(code: str, backend: str = "gimp") -> dict:
    return _call({"type": "exec_python", "code": code}, backend)


def _fill(template: str, **values) -> str:
    """Substitute __NAME__ placeholders (values already validated/literal)."""
    code = template
    for name, value in values.items():
        code = code.replace(f"__{name}__", value)
    return code


# --- validation --------------------------------------------------------------

_COLOR_RE = re.compile(r"^#?([0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")


def _color(value, name="color_hex"):
    m = _COLOR_RE.match(value or "")
    if not m:
        raise ValueError(f"{name} must be #RRGGBB or #RRGGBBAA, got {value!r}")
    return "#" + m.group(1).lower()


def _dim(value, name):
    value = int(value)
    if not 1 <= value <= _MAX_DIM:
        raise ValueError(f"{name} must be 1..{_MAX_DIM}, got {value}")
    return value


def _coord(value, name, minimum=-100000):
    value = int(value)
    if not minimum <= value <= 100000:
        raise ValueError(f"{name} out of range: {value}")
    return value


def _opacity(value):
    value = float(value)
    if not 0.0 <= value <= 100.0:
        raise ValueError(f"opacity must be 0..100, got {value}")
    return value


def _image_id(value):
    return None if value is None else int(value)


def _layer_id(value):
    return None if value is None else int(value)


def _existing_file(path, name="image_path"):
    if not path or not os.path.isfile(path):
        raise ValueError(f"{name} does not exist or is not a file: {path!r}")
    return os.path.abspath(path)


def _lit(value):
    """Python literal for embedding in generated bridge code.

    repr() (not json.dumps): None/True/False must stay Python, not
    null/true/false.
    """
    return repr(value)


# --- tools -------------------------------------------------------------------

@mcp.tool()
def backends_status() -> str:
    """
    Report both backends' status without launching anything: configured
    mode (auto/gui/headless), host:port, whether the bridge port is open,
    and the last autostarted pid/mode/display from the pidfiles.
    """
    out = {}
    for backend, label, host, port, mode, pidfile, pid_key, render_default in (
        ("gimp", "GIMP", GIMP_HOST, GIMP_PORT, GIMP_MODE, _AUTOSTART_PIDFILE, "gimp_pid", GIMP_RENDER_MODE),
        ("krita", "Krita", KRITA_HOST, KRITA_PORT, KRITA_MODE, _KRITA_PIDFILE, "krita_pid", KRITA_RENDER_MODE),
    ):
        recorded = _read_pidfile(pidfile) or {}
        out[backend] = {
            "label": label,
            "host": host,
            "port": port,
            "configured_mode": mode,
            "effective_mode": _effective_mode(mode),
            "render_mode_default": render_default,
            "port_open": _bridge_port_open(host, port),
            "autostart_pid": recorded.get(pid_key),
            "recorded_mode": recorded.get("mode"),
            "display": recorded.get("display"),
        }
    return json.dumps({"status": "ok", "backends": out})


@mcp.tool()
def gimp_ping() -> str:
    """Check the GIMP bridge is reachable and report its version/open images."""
    return json.dumps(_call({"type": "ping"}))


@mcp.tool()
def run_gimp_python(python_code: str) -> str:
    """
    Execute arbitrary GIMP 3.0 PyGObject code in the active GIMP session.

    Namespace: Gimp, GimpUi, Gegl, Gio, GLib, math, json, plus helpers
    get_image(image_id=None) [active image, else first], get_layer(img, layer_id=None) [selected layer, else top],
    image_info(img), layer_info(layer), show_image(img), close_image(img) (helpers raise RuntimeError with a
    useful message when an id/image is missing). Assign the value to return
    to `result` (str/int/float/bool/list/dict are passed through as-is,
    anything else is stringified). print() output is returned as "stdout".
    Everything else in the response is {"status": "ok"|"error", ...}.
    """
    if not python_code or not python_code.strip():
        raise ValueError("python_code must not be empty")
    return json.dumps(_exec(python_code))


@mcp.tool()
def create_canvas(width: int, height: int, background_hex: str = "#ffffff", name: str = "Untitled") -> str:
    """Create a fresh RGB image in GIMP filled with `background_hex` (#RRGGBB[AA]) and show it."""
    w, h = _dim(width, "width"), _dim(height, "height")
    color = _color(background_hex, "background_hex")
    code = _fill(
        """
img = Gimp.Image.new(__W__, __H__, Gimp.ImageBaseType.RGB)
layer = Gimp.Layer.new(img, __NAME__, __W__, __H__, Gimp.ImageType.RGB_IMAGE, 100.0, Gimp.LayerMode.NORMAL)
img.insert_layer(layer, None, 0)
Gimp.context_set_background(Gegl.Color.new(__COLOR__))
layer.fill(Gimp.FillType.BACKGROUND)
show_image(img)
result = {"image_id": img.get_id(), "layer_id": layer.get_id(), "width": __W__, "height": __H__}
""",
        W=str(w), H=str(h), NAME=_lit(name), COLOR=_lit(color),
    )
    return json.dumps(_exec(code))


@mcp.tool()
def create_canvas_and_draw_shapes(width: int, height: int, background_hex: str) -> str:
    """Backward-compatible alias for create_canvas with one Background layer."""
    return create_canvas(width, height, background_hex, name="Background")


@mcp.tool()
def open_image(image_path: str) -> str:
    """Open an image file from disk as a new image/display in GIMP."""
    path = _existing_file(image_path)
    code = _fill(
        """
file = Gio.File.new_for_path(__PATH__)
img = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, file)
show_image(img)
result = image_info(img)
""",
        PATH=_lit(path),
    )
    return json.dumps(_exec(code))


@mcp.tool()
def import_image_as_layer(
    image_path: str,
    layer_name: str = "AI Generated Layer",
    image_id: int = None,
    x: int = 0,
    y: int = 0,
    opacity: float = 100.0,
) -> str:
    """
    Load an image file into an existing image as a new top layer.

    Uses the active (else first) open image when `image_id` is None; x/y set the layer
    offset, opacity is 0..100.
    """
    path = _existing_file(image_path)
    code = _fill(
        """
img = get_image(__IMAGE_ID__)
file = Gio.File.new_for_path(__PATH__)
layer = Gimp.file_load_layer(Gimp.RunMode.NONINTERACTIVE, img, file)
if __LAYER_NAME__:
    layer.set_name(__LAYER_NAME__)
layer.set_opacity(__OPACITY__)
img.insert_layer(layer, None, 0)
layer.set_offsets(__X__, __Y__)
result = {"image_id": img.get_id(), **layer_info(layer)}
""",
        PATH=_lit(path), IMAGE_ID=_lit(_image_id(image_id)),
        LAYER_NAME=_lit(layer_name), OPACITY=repr(_opacity(opacity)),
        X=str(_coord(x, "x")), Y=str(_coord(y, "y")),
    )
    return json.dumps(_exec(code))


@mcp.tool()
def list_images(image_id: int = None) -> str:
    """
    List open GIMP images — or one image if `image_id` given.

    Each image reports its size/file, whether it is the active (focused)
    one, the UI-selected layer ids, and every layer (id, size, offset,
    opacity, blend mode, visibility, selected flag, is-text-layer).
    """
    return json.dumps(_call({"type": "list_images", "image_id": _image_id(image_id)}))


@mcp.tool()
def analyse_image(image_id: int = None, grid: int = 16) -> str:
    """
    Measure the current (or given) image: average and dominant colour,
    luminance min/mean/max, selection bounds, active/selected ids, full
    layer info, and a grid×grid map of sampled colours (grid ≤ 16).

    Colours are sampled from a flattened copy, so they describe the
    composited image the user sees, not a single layer.
    """
    grid = int(grid)
    if not 1 <= grid <= 64:
        raise ValueError(f"grid must be 1..64, got {grid}")
    return json.dumps(_call({
        "type": "analyse_image", "image_id": _image_id(image_id), "grid": grid,
    }))


@mcp.tool()
def sample_pixel(x: int, y: int, image_id: int = None) -> str:
    """Sample the composited colour at pixel (x, y) of an image (sRGB hex + linear RGBA)."""
    return json.dumps(_call({
        "type": "sample_pixel", "x": _coord(x, "x", minimum=0),
        "y": _coord(y, "y", minimum=0), "image_id": _image_id(image_id),
    }))


def _preview_content(res) -> list:
    if res.get("status") != "ok":
        raise RuntimeError(res.get("error", f"Preview failed: {res}"))
    path = res["path"]
    if res.get("size_bytes", 0) > 25 * 1024 * 1024:
        raise RuntimeError(f"Preview too large ({res['size_bytes']} bytes); try a smaller max_dimension")
    with open(path, "rb") as f:
        b64 = base64.b64encode(f.read()).decode("utf-8")
    return [ImageContent(type="image", data=b64, mimeType="image/png")]


@mcp.tool()
def inspect_canvas(image_id: int = None, max_dimension: int = 1280) -> list:
    """
    Render the current canvas to PNG and return it as an image for visual inspection.

    `max_dimension` downscales the preview copy (the user's image is not
    modified); pass 0 for full size. Raises on bridge/no-image errors.
    """
    return _preview_content(_call({
        "type": "export_preview",
        "image_id": _image_id(image_id),
        "max_dimension": int(max_dimension) if max_dimension else None,
    }))


@mcp.tool()
def inspect_region(
    x: int,
    y: int,
    width: int,
    height: int,
    image_id: int = None,
    max_dimension: int = 768,
) -> list:
    """
    Return a zoomed PNG of one region of the canvas for detailed inspection
    (e.g. checking faces/text in a corner). The live image is not modified;
    the region is cropped from a flattened copy.
    """
    return _preview_content(_call({
        "type": "export_preview",
        "image_id": _image_id(image_id),
        "max_dimension": int(max_dimension) if max_dimension else None,
        "region": {
            "x": _coord(x, "x", minimum=0), "y": _coord(y, "y", minimum=0),
            "width": _dim(width, "width"), "height": _dim(height, "height"),
        },
    }))


@mcp.tool()
def add_layer(
    image_id: int = None,
    name: str = "New Layer",
    width: int = None,
    height: int = None,
    fill: str = "transparent",
    opacity: float = 100.0,
    x: int = 0,
    y: int = 0,
) -> str:
    """
    Add a layer to an image (size defaults to the image size).

    `fill` is one of: transparent, foreground, background, white.
    """
    fill_types = {
        "transparent": "TRANSPARENT",
        "foreground": "FOREGROUND",
        "background": "BACKGROUND",
        "white": "WHITE",
    }
    if fill not in fill_types:
        raise ValueError(f"fill must be one of {sorted(fill_types)}, got {fill!r}")
    code = _fill(
        """
img = get_image(__IMAGE_ID__)
w = __W__ if __W__ is not None else img.get_width()
h = __H__ if __H__ is not None else img.get_height()
layer = Gimp.Layer.new(img, __NAME__, w, h, Gimp.ImageType.RGBA_IMAGE, __OPACITY__, Gimp.LayerMode.NORMAL)
img.insert_layer(layer, None, 0)
layer.fill(Gimp.FillType.__FILL__)
layer.set_offsets(__X__, __Y__)
result = {"image_id": img.get_id(), **layer_info(layer)}
""",
        IMAGE_ID=_lit(_image_id(image_id)), NAME=_lit(name),
        W=_lit(_dim(width, "width")) if width else "None",
        H=_lit(_dim(height, "height")) if height else "None",
        OPACITY=repr(_opacity(opacity)), FILL=fill_types[fill],
        X=str(_coord(x, "x")), Y=str(_coord(y, "y")),
    )
    return json.dumps(_exec(code))


@mcp.tool()
def add_text_layer(
    text: str,
    image_id: int = None,
    x: int = 0,
    y: int = 0,
    size_px: int = 48,
    color_hex: str = None,
    font_name: str = None,
) -> str:
    """Add a text layer (color_hex #RRGGBB[AA] optional, font_name optional; defaults to current GIMP font)."""
    if not text or not text.strip() or len(text) > 1000:
        raise ValueError("text must be 1..1000 non-blank characters")
    size = _dim(size_px, "size_px")
    code = _fill(
        """
img = get_image(__IMAGE_ID__)
font = Gimp.Font.get_by_name(__FONT__) if __FONT__ else None
if font is None:
    font = Gimp.context_get_font()
layer = Gimp.TextLayer.new(img, __TEXT__, font, float(__SIZE__), Gimp.Unit.pixel())
img.insert_layer(layer, None, 0)
layer.set_offsets(__X__, __Y__)
if __COLOR__:
    layer.set_color(Gegl.Color.new(__COLOR__))
result = {"image_id": img.get_id(), **layer_info(layer)}
""",
        IMAGE_ID=_lit(_image_id(image_id)), TEXT=_lit(text),
        FONT=_lit(font_name), SIZE=str(size),
        COLOR=_lit(_color(color_hex) if color_hex else None),
        X=str(_coord(x, "x")), Y=str(_coord(y, "y")),
    )
    return json.dumps(_exec(code))


def _drawing_layer_code(layer_id, layer_name):
    return _fill(
        """
if __LAYER_ID__ is not None:
    layer = get_layer(img, __LAYER_ID__)
else:
    layer = Gimp.Layer.new(img, __LAYER_NAME__, img.get_width(), img.get_height(), Gimp.ImageType.RGBA_IMAGE, 100.0, Gimp.LayerMode.NORMAL)
    img.insert_layer(layer, None, 0)
""",
        LAYER_ID=_lit(_layer_id(layer_id)), LAYER_NAME=_lit(layer_name),
    )


@mcp.tool()
def draw_line(
    x1: int,
    y1: int,
    x2: int,
    y2: int,
    color_hex: str = "#000000",
    brush_size: float = 5.0,
    image_id: int = None,
    layer_id: int = None,
    layer_name: str = "Drawing",
    brush_name: str = None,
) -> str:
    """
    Paint a straight line with a brush.

    Draws on `layer_id` if given (coordinates are then relative to that
    layer's top-left), otherwise on a new transparent layer `layer_name`.
    `brush_name` selects a GIMP brush by name (e.g. "2. Block 01");
    unknown names fall back to the current brush (see `brush_used`).
    """
    if not 0 < float(brush_size) <= 1000:
        raise ValueError(f"brush_size must be 0..1000, got {brush_size}")
    code = (
        f"img = get_image({_lit(_image_id(image_id))})\n"
        + _drawing_layer_code(layer_id, layer_name)
        + _fill(
            """
Gimp.context_set_foreground(Gegl.Color.new(__COLOR__))
if __BRUSH__:
    _brush = Gimp.Brush.get_by_name(__BRUSH__)
    if _brush is not None:
        Gimp.context_set_brush(_brush)
Gimp.context_set_brush_size(__SIZE__)
Gimp.paintbrush_default(layer, [float(__X1__), float(__Y1__), float(__X2__), float(__Y2__)])
try:
    _used = Gimp.context_get_brush().get_name()
except Exception:
    _used = __BRUSH__
result = {"image_id": img.get_id(), **layer_info(layer), "brush_used": _used}
""",
            COLOR=_lit(_color(color_hex)), SIZE=repr(float(brush_size)),
            BRUSH=_lit(brush_name),
            X1=str(_coord(x1, "x1")), Y1=str(_coord(y1, "y1")),
            X2=str(_coord(x2, "x2")), Y2=str(_coord(y2, "y2")),
        )
    )
    return json.dumps(_exec(code))


@mcp.tool()
def list_gimp_brushes(filter_str: str = "") -> str:
    """List installed GIMP brush names (optionally filtered by a substring pattern)."""
    code = _fill(
        """
try:
    _r = Gimp.brushes_get_list(__F__)
except Exception as _e:
    raise RuntimeError(f"brushes_get_list failed: {_e}")
_names = []
def _collect(_x):
    if isinstance(_x, (list, tuple)):
        for _v in _x:
            _collect(_v)
    elif hasattr(_x, "get_name"):
        try:
            _names.append(_x.get_name())
        except Exception:
            pass
    elif isinstance(_x, str):
        for _part in _x.replace("\\r", "\\n").split("\\n"):
            _part = _part.strip()
            if _part and not _part.lstrip("-").isdigit():
                _names.append(_part)
_collect(_r)
result = {"brushes": sorted(set(_names)), "count": len(set(_names))}
""",
        F=_lit(filter_str or ""),
    )
    return json.dumps(_exec(code))


@mcp.tool()
def paint_strokes(
    points: list,
    color_hex: str = "#000000",
    brush_size: float = 5.0,
    brush_name: str = None,
    hardness: float = None,
    opacity: float = 100.0,
    image_id: int = None,
    layer_id: int = None,
    layer_name: str = "Drawing",
    paint_method: str = "paintbrush",
    dynamics_name: str = None,
) -> str:
    """
    Paint a freehand polyline with GIMP's real brush engine.

    `points` is a list of [x, y] pairs (at least 2). `brush_name` selects
    a GIMP brush by name (unknown names fall back to the current brush;
    the result reports `brush_used`). `hardness` is 0..1, `opacity` 0..100.
    `paint_method`: paintbrush (default), airbrush, eraser, or smudge.
    `dynamics_name` selects brush dynamics (e.g. "Pressure Size").
    Draws on `layer_id` if given (layer-local coordinates), else on a new
    transparent layer `layer_name`.
    """
    _methods = {
        "paintbrush": "paintbrush_default",
        "airbrush": "airbrush_default",
        "eraser": "eraser_default",
        "smudge": "smudge_default",
    }
    if paint_method not in _methods:
        raise ValueError(f"paint_method must be one of {sorted(_methods)}, got {paint_method!r}")
    if not isinstance(points, (list, tuple)) or len(points) < 2:
        raise ValueError("points must be a list of at least 2 [x, y] pairs")
    flat = []
    for p in points:
        if not isinstance(p, (list, tuple)) or len(p) != 2:
            raise ValueError(f"each point must be an [x, y] pair, got {p!r}")
        flat += [float(_coord(p[0], "x")), float(_coord(p[1], "y"))]
    if not 0 < float(brush_size) <= 1000:
        raise ValueError(f"brush_size must be 0..1000, got {brush_size}")
    if hardness is not None and not 0.0 <= float(hardness) <= 1.0:
        raise ValueError(f"hardness must be 0..1, got {hardness}")
    code = (
        f"img = get_image({_lit(_image_id(image_id))})\n"
        + _drawing_layer_code(layer_id, layer_name)
        + _fill(
            """
Gimp.context_set_foreground(Gegl.Color.new(__COLOR__))
Gimp.context_set_opacity(__OPACITY__)
if __BRUSH__:
    _brush = Gimp.Brush.get_by_name(__BRUSH__)
    if _brush is not None:
        Gimp.context_set_brush(_brush)
if __HARD__ is not None:
    Gimp.context_set_brush_hardness(__HARD__)
if __DYN__:
    Gimp.context_set_dynamics_name(__DYN__)
Gimp.context_set_brush_size(__SIZE__)
getattr(Gimp, __FN__)(layer, __PTS__)
try:
    _used = Gimp.context_get_brush().get_name()
except Exception:
    _used = __BRUSH__
try:
    _dyn_used = Gimp.context_get_dynamics_name()
except Exception:
    _dyn_used = __DYN__
result = {"image_id": img.get_id(), **layer_info(layer), "brush_used": _used, "dynamics_used": _dyn_used, "method": __METHOD__, "points": __NPOINTS__}
""",
            COLOR=_lit(_color(color_hex)), OPACITY=repr(_opacity(opacity)),
            BRUSH=_lit(brush_name),
            HARD=repr(float(hardness)) if hardness is not None else "None",
            DYN=_lit(dynamics_name), FN=_lit(_methods[paint_method]),
            METHOD=_lit(paint_method),
            SIZE=repr(float(brush_size)), PTS=repr(flat), NPOINTS=str(len(points)),
        )
    )
    return json.dumps(_exec(code))


@mcp.tool()
def draw_rectangle_outline(
    x: int,
    y: int,
    width: int,
    height: int,
    color_hex: str = "#000000",
    brush_size: float = 3.0,
    image_id: int = None,
    layer_id: int = None,
    layer_name: str = "Drawing",
) -> str:
    """Paint a rectangle outline (see draw_line for layer/coordinate semantics)."""
    if not 0 < float(brush_size) <= 1000:
        raise ValueError(f"brush_size must be 0..1000, got {brush_size}")
    x, y = _coord(x, "x"), _coord(y, "y")
    w, h = _dim(width, "width"), _dim(height, "height")
    code = (
        f"img = get_image({_lit(_image_id(image_id))})\n"
        + _drawing_layer_code(layer_id, layer_name)
        + _fill(
            """
Gimp.context_set_foreground(Gegl.Color.new(__COLOR__))
Gimp.context_set_brush_size(__SIZE__)
pts = [__X__, __Y__, __X2__, __Y__, __X2__, __Y2__, __X__, __Y2__, __X__, __Y__]
Gimp.paintbrush_default(layer, [float(p) for p in pts])
result = {"image_id": img.get_id(), **layer_info(layer)}
""",
            COLOR=_lit(_color(color_hex)), SIZE=repr(float(brush_size)),
            X=str(x), Y=str(y), X2=str(x + w), Y2=str(y + h),
        )
    )
    return json.dumps(_exec(code))


@mcp.tool()
def fill_rectangle(
    x: int,
    y: int,
    width: int,
    height: int,
    color_hex: str = "#ff0000",
    layer_name: str = "Rectangle",
    opacity: float = 100.0,
    image_id: int = None,
) -> str:
    """Add a solid-color rectangle as its own layer at (x, y)."""
    code = _fill(
        """
img = get_image(__IMAGE_ID__)
Gimp.context_set_foreground(Gegl.Color.new(__COLOR__))
layer = Gimp.Layer.new(img, __NAME__, __W__, __H__, Gimp.ImageType.RGBA_IMAGE, __OPACITY__, Gimp.LayerMode.NORMAL)
img.insert_layer(layer, None, 0)
layer.fill(Gimp.FillType.FOREGROUND)
layer.set_offsets(__X__, __Y__)
result = {"image_id": img.get_id(), **layer_info(layer)}
""",
        IMAGE_ID=_lit(_image_id(image_id)), COLOR=_lit(_color(color_hex)),
        NAME=_lit(layer_name), W=str(_dim(width, "width")), H=str(_dim(height, "height")),
        OPACITY=repr(_opacity(opacity)),
        X=str(_coord(x, "x")), Y=str(_coord(y, "y")),
    )
    return json.dumps(_exec(code))


@mcp.tool()
def fill_ellipse(
    x: int,
    y: int,
    width: int,
    height: int,
    color_hex: str = "#0000ff",
    layer_name: str = "Ellipse",
    opacity: float = 100.0,
    image_id: int = None,
) -> str:
    """Add a solid-color filled ellipse as its own layer at (x, y), bounding box width x height."""
    code = _fill(
        """
img = get_image(__IMAGE_ID__)
Gimp.context_set_foreground(Gegl.Color.new(__COLOR__))
Gimp.context_set_opacity(100.0)
Gimp.context_set_brush_size(3.0)
layer = Gimp.Layer.new(img, __NAME__, __W__, __H__, Gimp.ImageType.RGBA_IMAGE, __OPACITY__, Gimp.LayerMode.NORMAL)
img.insert_layer(layer, None, 0)
for row in range(__H__):
    dy = (row + 0.5) / __H__ * 2.0 - 1.0
    half = math.sqrt(max(0.0, 1.0 - dy * dy)) * __W__ / 2.0
    Gimp.paintbrush_default(layer, [__W__ / 2.0 - half, row + 0.5, __W__ / 2.0 + half, row + 0.5])
layer.set_offsets(__X__, __Y__)
result = {"image_id": img.get_id(), **layer_info(layer)}
""",
        IMAGE_ID=_lit(_image_id(image_id)), COLOR=_lit(_color(color_hex)),
        NAME=_lit(layer_name), W=str(_dim(width, "width")), H=str(_dim(height, "height")),
        OPACITY=repr(_opacity(opacity)),
        X=str(_coord(x, "x")), Y=str(_coord(y, "y")),
    )
    return json.dumps(_exec(code))


@mcp.tool()
def set_layer_properties(
    image_id: int,
    layer_id: int,
    name: str = None,
    opacity: float = None,
    visible: bool = None,
    x: int = None,
    y: int = None,
    mode: str = None,
) -> str:
    """Update a layer's name/opacity (0..100)/visibility/offset/blend mode; only provided fields change. `mode` is a Gimp.LayerMode name (e.g. MULTIPLY, SCREEN, OVERLAY, NORMAL)."""
    if mode is not None and mode.upper() not in _LAYER_MODES:
        raise ValueError(f"mode must be a Gimp.LayerMode name such as NORMAL, MULTIPLY, SCREEN, OVERLAY; got {mode!r}")
    code = _fill(
        """
img = get_image(__IMAGE_ID__)
layer = get_layer(img, __LAYER_ID__)
if __NAME__ is not None:
    layer.set_name(__NAME__)
if __OPACITY__ is not None:
    layer.set_opacity(__OPACITY__)
if __VISIBLE__ is not None:
    layer.set_visible(__VISIBLE__)
if __MODE__:
    layer.set_mode(getattr(Gimp.LayerMode, __MODE__))
_offx = __X__ if __X__ is not None else layer.get_offsets()[1]
_offy = __Y__ if __Y__ is not None else layer.get_offsets()[2]
layer.set_offsets(_offx, _offy)
result = {"image_id": img.get_id(), **layer_info(layer)}
""",
        IMAGE_ID=_lit(_image_id(image_id)), LAYER_ID=_lit(_layer_id(layer_id)),
        NAME=_lit(name),
        OPACITY=repr(_opacity(opacity)) if opacity is not None else "None",
        VISIBLE=_lit(visible),
        MODE=_lit(mode.upper() if mode else None),
        X=_lit(_coord(x, "x")) if x is not None else "None",
        Y=_lit(_coord(y, "y")) if y is not None else "None",
    )
    return json.dumps(_exec(code))


@mcp.tool()
def duplicate_layer(image_id: int, layer_id: int) -> str:
    """Duplicate a layer (copy becomes the new top layer)."""
    code = _fill(
        """
img = get_image(__IMAGE_ID__)
layer = get_layer(img, __LAYER_ID__)
copy = layer.copy()
img.insert_layer(copy, None, 0)
result = {"image_id": img.get_id(), **layer_info(copy)}
""",
        IMAGE_ID=_lit(_image_id(image_id)), LAYER_ID=_lit(_layer_id(layer_id)),
    )
    return json.dumps(_exec(code))


@mcp.tool()
def delete_layer(image_id: int, layer_id: int) -> str:
    """Delete a layer by id."""
    code = _fill(
        """
img = get_image(__IMAGE_ID__)
layer = get_layer(img, __LAYER_ID__)
info = {"image_id": img.get_id(), "deleted_layer_id": layer.get_id(), "name": layer.get_name()}
if not img.remove_layer(layer):
    raise RuntimeError(f"remove_layer failed for layer {info['deleted_layer_id']}")
result = info
""",
        IMAGE_ID=_lit(_image_id(image_id)), LAYER_ID=_lit(_layer_id(layer_id)),
    )
    return json.dumps(_exec(code))


@mcp.tool()
def resize_image(width: int, height: int, image_id: int = None) -> str:
    """Scale an image (all layers) to width x height."""
    code = _fill(
        """
img = get_image(__IMAGE_ID__)
if not img.scale(__W__, __H__):
    raise RuntimeError(f"scale to __W__x__H__ failed")
result = image_info(img)
""",
        IMAGE_ID=_lit(_image_id(image_id)),
        W=str(_dim(width, "width")), H=str(_dim(height, "height")),
    )
    return json.dumps(_exec(code))


@mcp.tool()
def crop_image(x: int, y: int, width: int, height: int, image_id: int = None) -> str:
    """Crop an image to width x height at offset (x, y)."""
    code = _fill(
        """
img = get_image(__IMAGE_ID__)
if not img.crop(__W__, __H__, __X__, __Y__):
    raise RuntimeError("crop failed (is the crop rectangle inside the image?)")
result = image_info(img)
""",
        IMAGE_ID=_lit(_image_id(image_id)),
        W=str(_dim(width, "width")), H=str(_dim(height, "height")),
        X=str(_coord(x, "x", minimum=0)), Y=str(_coord(y, "y", minimum=0)),
    )
    return json.dumps(_exec(code))


@mcp.tool()
def rotate_image(degrees: int, image_id: int = None) -> str:
    """Rotate an image by 90, 180 or 270 degrees (clockwise)."""
    rotations = {90: "DEGREES90", 180: "DEGREES180", 270: "DEGREES270", -90: "DEGREES270", -180: "DEGREES180", -270: "DEGREES90"}
    if int(degrees) not in rotations:
        raise ValueError(f"degrees must be one of {sorted(rotations)}, got {degrees}")
    code = _fill(
        """
img = get_image(__IMAGE_ID__)
if not img.rotate(Gimp.RotationType.__ROT__):
    raise RuntimeError("rotate failed")
result = image_info(img)
""",
        IMAGE_ID=_lit(_image_id(image_id)), ROT=rotations[int(degrees)],
    )
    return json.dumps(_exec(code))


@mcp.tool()
def apply_adjustment(
    image_id: int = None,
    layer_id: int = None,
    brightness: float = None,
    contrast: float = None,
    desaturate: str = None,
    invert: bool = None,
) -> str:
    """
    Apply colour adjustments to a layer (default: selected/top layer): brightness/contrast (-1.0..1.0, 0 = neutral), desaturate mode (LIGHTNESS, LUMA, AVERAGE, LUMINANCE, VALUE), and/or invert. At least one adjustment is required.
    """
    if brightness is None and contrast is None and desaturate is None and invert is None:
        raise ValueError("provide at least one of brightness, contrast, desaturate, invert")
    for label, value in (("brightness", brightness), ("contrast", contrast)):
        if value is not None and not -1.0 <= float(value) <= 1.0:
            raise ValueError(f"{label} must be -1.0..1.0, got {value}")
    if desaturate is not None and desaturate.upper() not in ("LIGHTNESS", "LUMA", "AVERAGE", "LUMINANCE", "VALUE"):
        raise ValueError(f"desaturate must be LIGHTNESS/LUMA/AVERAGE/LUMINANCE/VALUE, got {desaturate!r}")
    code = _fill(
        """
img = get_image(__IMAGE_ID__)
layer = get_layer(img, __LAYER_ID__)
if __BC__:
    if not layer.brightness_contrast(__BRIGHT__, __CONTRAST__):
        raise RuntimeError("brightness_contrast failed")
if __DESAT__ is not None:
    if not layer.desaturate(getattr(Gimp.DesaturateMode, __DESAT__)):
        raise RuntimeError("desaturate failed")
if __INVERT__ is not None:
    if not layer.invert(__INVERT__):
        raise RuntimeError("invert failed")
result = {"image_id": img.get_id(), **layer_info(layer)}
""",
        IMAGE_ID=_lit(_image_id(image_id)), LAYER_ID=_lit(_layer_id(layer_id)),
        BC=_lit(brightness is not None or contrast is not None),
        BRIGHT=repr(float(brightness)) if brightness is not None else "0.0",
        CONTRAST=repr(float(contrast)) if contrast is not None else "0.0",
        DESAT=_lit(desaturate.upper() if desaturate else None),
        INVERT=_lit(invert),
    )
    return json.dumps(_exec(code))


@mcp.tool()
def flip_image(orientation: str = "horizontal", image_id: int = None) -> str:
    """Flip the whole image horizontally or vertically."""
    if orientation not in ("horizontal", "vertical"):
        raise ValueError(f"orientation must be 'horizontal' or 'vertical', got {orientation!r}")
    code = _fill(
        """
img = get_image(__IMAGE_ID__)
if not img.flip(Gimp.OrientationType.__ORIENT__):
    raise RuntimeError("flip failed")
result = image_info(img)
""",
        IMAGE_ID=_lit(_image_id(image_id)), ORIENT=orientation.upper(),
    )
    return json.dumps(_exec(code))


@mcp.tool()
def select_rectangle(
    x: int,
    y: int,
    width: int,
    height: int,
    image_id: int = None,
    operation: str = "replace",
) -> str:
    """
    Set the image selection to a rectangle (operation: replace/add/subtract/intersect).

    Returns the resulting selection bounds. Pair with fill_selection,
    crop via run_gimp_python, or analyse_image to read the selection.
    """
    ops = {"replace": "REPLACE", "add": "ADD", "subtract": "SUBTRACT", "intersect": "INTERSECT"}
    if operation not in ops:
        raise ValueError(f"operation must be one of {sorted(ops)}, got {operation!r}")
    code = _fill(
        """
img = get_image(__IMAGE_ID__)
if not img.select_rectangle(Gimp.ChannelOps.__OP__, __X__, __Y__, __W__, __H__):
    raise RuntimeError("select_rectangle failed")
_ok, _ne, _x1, _y1, _x2, _y2 = Gimp.Selection.bounds(img)
result = {"image_id": img.get_id(), "selection": {"non_empty": bool(_ne), "x1": _x1, "y1": _y1, "x2": _x2, "y2": _y2, "width": _x2 - _x1, "height": _y2 - _y1}}
""",
        IMAGE_ID=_lit(_image_id(image_id)), OP=ops[operation],
        X=repr(float(_coord(x, "x", minimum=0))), Y=repr(float(_coord(y, "y", minimum=0))),
        W=repr(float(_dim(width, "width"))), H=repr(float(_dim(height, "height"))),
    )
    return json.dumps(_exec(code))


@mcp.tool()
def fill_selection(color_hex: str, image_id: int = None, layer_id: int = None) -> str:
    """
    Fill the current selection on a layer (default: selected/top) with a solid colour.

    With no selection active this fills the whole layer — select first
    with select_rectangle. Returns the layer info.
    """
    code = _fill(
        """
img = get_image(__IMAGE_ID__)
layer = get_layer(img, __LAYER_ID__)
Gimp.context_set_foreground(Gegl.Color.new(__COLOR__))
if not layer.edit_fill(Gimp.FillType.FOREGROUND):
    raise RuntimeError("edit_fill failed")
result = {"image_id": img.get_id(), **layer_info(layer)}
""",
        IMAGE_ID=_lit(_image_id(image_id)), LAYER_ID=_lit(_layer_id(layer_id)),
        COLOR=_lit(_color(color_hex)),
    )
    return json.dumps(_exec(code))


@mcp.tool()
def clear_selection(image_id: int = None) -> str:
    """Clear (select-none) the image selection."""
    code = _fill(
        """
img = get_image(__IMAGE_ID__)
if not Gimp.Selection.none(img):
    raise RuntimeError("clearing the selection failed")
result = {"image_id": img.get_id(), "selection_cleared": True}
""",
        IMAGE_ID=_lit(_image_id(image_id)),
    )
    return json.dumps(_exec(code))


@mcp.tool()
def edit_text_layer(
    image_id: int,
    layer_id: int,
    text: str = None,
    color_hex: str = None,
    font_name: str = None,
) -> str:
    """Edit an existing text layer's text, colour, and/or font. At least one change is required."""
    if text is None and color_hex is None and font_name is None:
        raise ValueError("provide at least one of text, color_hex, font_name")
    if text is not None and (not text.strip() or len(text) > 1000):
        raise ValueError("text must be 1..1000 non-blank characters")
    code = _fill(
        """
img = get_image(__IMAGE_ID__)
layer = get_layer(img, __LAYER_ID__)
if not layer.is_text_layer():
    raise RuntimeError(f"Layer {layer.get_id()} ('{layer.get_name()}') is not a text layer")
if __TEXT__ is not None:
    layer.set_text(__TEXT__)
if __FONT__:
    font = Gimp.Font.get_by_name(__FONT__)
    if font is not None:
        layer.set_font(font)
if __COLOR__:
    layer.set_color(Gegl.Color.new(__COLOR__))
result = {"image_id": img.get_id(), **layer_info(layer), "text": layer.get_text()}
""",
        IMAGE_ID=_lit(_image_id(image_id)), LAYER_ID=_lit(_layer_id(layer_id)),
        TEXT=_lit(text), FONT=_lit(font_name),
        COLOR=_lit(_color(color_hex) if color_hex else None),
    )
    return json.dumps(_exec(code))


@mcp.tool()
def export_layer(path: str, image_id: int = None, layer_id: int = None) -> str:
    """
    Export a single layer (default: selected/top) to `path` (.png/.jpg/.jpeg/.xcf) as its own image.
    """
    ext = os.path.splitext(path or "")[1].lower()
    if ext not in (".png", ".jpg", ".jpeg", ".xcf"):
        raise ValueError(f"path must end in .png, .jpg, .jpeg or .xcf, got {path!r}")
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    return json.dumps(_call({
        "type": "export_layer",
        "path": os.path.abspath(path),
        "image_id": _image_id(image_id),
        "layer_id": _layer_id(layer_id),
    }))


@mcp.tool()
def save_image(path: str, image_id: int = None) -> str:
    """
    Export/save an image to `path` (.png, .jpg/.jpeg flatten a copy; .xcf saves the live image).

    The user's image is not flattened or otherwise modified by png/jpg exports.
    """
    ext = os.path.splitext(path or "")[1].lower()
    if ext not in (".png", ".jpg", ".jpeg", ".xcf"):
        raise ValueError(f"path must end in .png, .jpg, .jpeg or .xcf, got {path!r}")
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    return json.dumps(_call({
        "type": "export_image",
        "path": os.path.abspath(path),
        "image_id": _image_id(image_id),
        "flatten": ext != ".xcf",
    }))


@mcp.tool()
def close_image(image_id: int = None) -> str:
    """Close an image in GIMP without prompting (unsaved changes are discarded). Defaults to the active (else first) open image."""
    code = _fill(
        """
img = get_image(__IMAGE_ID__)
info = {"closed_image_id": img.get_id(), "name": img.get_name()}
close_image(img)  # bridge helper: deletes tracked display first, raises on failure
result = info
""",
        IMAGE_ID=_lit(_image_id(image_id)),
    )
    return json.dumps(_exec(code))


# --- Krita tools -------------------------------------------------------------
# Krita documents/layers are addressed by name (or list index); None means
# the active document / active node. The Krita bridge (port 9878) speaks
# the same framed protocol as the GIMP bridge.

def _doc_ref(value):
    if value is None or isinstance(value, int):
        return value
    if not str(value):
        raise ValueError("document name must not be empty")
    return str(value)


def _krita_call(payload: dict) -> dict:
    return _call(payload, "krita")


def _krita_exec(code: str) -> dict:
    return _call({"type": "exec_python", "code": code}, "krita")


@mcp.tool()
def krita_ping() -> str:
    """Check the Krita bridge is reachable and report version/open documents (also triggers Krita autostart)."""
    return json.dumps(_krita_call({"type": "ping"}))


@mcp.tool()
def run_krita_python(python_code: str) -> str:
    """
    Execute arbitrary Krita Python code in the active Krita session.

    Namespace: Krita, QColor, QImage, QByteArray, Qt, math, json, plus helpers
    get_document(name=None) [active, else first], get_layer(doc, name=None)
    [active node, else top paint layer], document_info(doc), node_info(node),
    show_document(doc), and pixel-painting helpers fill_rect/fill_ellipse/
    fill_polygon/fill_layer/paint_polyline/flip_document (all take
    (doc, node, ...)). Assign to `result`; print() output returns as "stdout".
    """
    if not python_code or not python_code.strip():
        raise ValueError("python_code must not be empty")
    return json.dumps(_krita_exec(python_code))


@mcp.tool()
def krita_create_canvas(width: int, height: int, background_hex: str = "#ffffff", name: str = "Untitled") -> str:
    """Create a fresh RGBA document in Krita filled with `background_hex` (#RRGGBB[AA]) and show it."""
    w, h = _dim(width, "width"), _dim(height, "height")
    color = _color(background_hex, "background_hex")
    code = _fill(
        """
doc = Krita.instance().createDocument(__W__, __H__, __NAME__, "RGBA", "U8", "sRGB built-in", 72.0)
if doc is None:
    raise RuntimeError("Krita createDocument returned None")
show_document(doc)
nodes = doc.topLevelNodes()
if nodes:
    layer = nodes[0]
else:
    layer = doc.createNode("Background", "paintlayer")
    doc.rootNode().addChildNode(layer, None)
layer.setName("Background")
fill_layer(doc, layer, __COLOR__)
result = {"document_id": doc.name(), "image_id": doc.name(), "name": doc.name(), "layer_id": layer.name(), "width": doc.width(), "height": doc.height()}
""",
        W=str(w), H=str(h), NAME=_lit(name), COLOR=_lit(color),
    )
    return json.dumps(_krita_exec(code))


@mcp.tool()
def krita_open_image(image_path: str) -> str:
    """Open an image file from disk as a new document in Krita."""
    path = _existing_file(image_path)
    return json.dumps(_krita_call({"type": "open_image", "path": path}))


@mcp.tool()
def krita_list_images(document: str = None) -> str:
    """
    List open Krita documents — or one document if `document` (name or index) given.

    Each document reports size/file, whether it is active, the active node
    name, and every node (name, type, opacity, visibility, selected flag).
    """
    return json.dumps(_krita_call({"type": "list_images", "document": _doc_ref(document)}))


@mcp.tool()
def krita_analyse_image(document: str = None, grid: int = 16) -> str:
    """
    Measure a Krita document (default: active): average/dominant colour,
    luminance min/mean/max, layer info, and a grid×grid sampled-colour map
    (grid ≤ 16). Colours come from the flattened projection.
    """
    grid = int(grid)
    if not 1 <= grid <= 64:
        raise ValueError(f"grid must be 1..64, got {grid}")
    return json.dumps(_krita_call({
        "type": "analyse_image", "document": _doc_ref(document), "grid": grid,
    }))


@mcp.tool()
def krita_sample_pixel(x: int, y: int, document: str = None) -> str:
    """Sample the composited colour at pixel (x, y) of a Krita document (sRGB hex + linear RGBA)."""
    return json.dumps(_krita_call({
        "type": "sample_pixel", "x": _coord(x, "x", minimum=0),
        "y": _coord(y, "y", minimum=0), "document": _doc_ref(document),
    }))


@mcp.tool()
def krita_inspect_canvas(document: str = None, max_dimension: int = 1280) -> list:
    """Render a Krita document to PNG and return it as an image for visual inspection (live document untouched)."""
    return _preview_content(_krita_call({
        "type": "export_preview", "document": _doc_ref(document),
        "max_dimension": int(max_dimension) if max_dimension else None,
    }))


@mcp.tool()
def krita_inspect_region(
    x: int, y: int, width: int, height: int,
    document: str = None, max_dimension: int = 768,
) -> list:
    """Return a zoomed PNG of one region of a Krita document for detailed inspection."""
    return _preview_content(_krita_call({
        "type": "export_preview", "document": _doc_ref(document),
        "max_dimension": int(max_dimension) if max_dimension else None,
        "region": {
            "x": _coord(x, "x", minimum=0), "y": _coord(y, "y", minimum=0),
            "width": _dim(width, "width"), "height": _dim(height, "height"),
        },
    }))


def _krita_new_layer_code(layer_name_literal):
    return _fill(
        """
node = doc.createNode(__LAYER_NAME__, "paintlayer")
above = doc.activeNode()
doc.rootNode().addChildNode(node, above)
if node.name() not in [n.name() for n in doc.topLevelNodes()]:
    raise RuntimeError("addChildNode failed for new layer")
""",
        LAYER_NAME=layer_name_literal,
    )


@mcp.tool()
def krita_add_layer(
    name: str = "New Layer",
    document: str = None,
    opacity: float = 100.0,
    color_hex: str = None,
) -> str:
    """Add a paint layer to a Krita document (default: active), optionally filled with `color_hex`."""
    code = (
        f"doc = get_document({_lit(_doc_ref(document))})\n"
        + _krita_new_layer_code(_lit(name))
        + _fill(
            """
node.setOpacity(__OPACITY__)
if __COLOR__:
    fill_layer(doc, node, __COLOR__)
result = {"document_id": doc.name(), "image_id": doc.name(), **node_info(node, doc)}
""",
            OPACITY=str(int(round(_opacity(opacity) / 100.0 * 255))),
            COLOR=_lit(_color(color_hex) if color_hex else None),
        )
    )
    return json.dumps(_krita_exec(code))


@mcp.tool()
def krita_fill_rectangle(
    x: int, y: int, width: int, height: int,
    color_hex: str = "#ff0000", layer_name: str = "Rectangle",
    opacity: float = 100.0, document: str = None,
) -> str:
    """Add a solid-colour rectangle as its own paint layer in Krita at (x, y)."""
    code = (
        f"doc = get_document({_lit(_doc_ref(document))})\n"
        + _krita_new_layer_code(_lit(layer_name))
        + _fill(
            """
node.setOpacity(__OPACITY__)
fill_rect(doc, node, __X__, __Y__, __W__, __H__, __COLOR__)
result = {"document_id": doc.name(), "image_id": doc.name(), **node_info(node, doc)}
""",
            OPACITY=str(int(round(_opacity(opacity) / 100.0 * 255))),
            COLOR=_lit(_color(color_hex)),
            X=str(_coord(x, "x")), Y=str(_coord(y, "y")),
            W=str(_dim(width, "width")), H=str(_dim(height, "height")),
        )
    )
    return json.dumps(_krita_exec(code))


@mcp.tool()
def krita_fill_ellipse(
    x: int, y: int, width: int, height: int,
    color_hex: str = "#0000ff", layer_name: str = "Ellipse",
    opacity: float = 100.0, document: str = None,
) -> str:
    """Add a solid-colour filled ellipse as its own paint layer in Krita at (x, y)."""
    code = (
        f"doc = get_document({_lit(_doc_ref(document))})\n"
        + _krita_new_layer_code(_lit(layer_name))
        + _fill(
            """
node.setOpacity(__OPACITY__)
fill_ellipse(doc, node, __X__, __Y__, __W__, __H__, __COLOR__)
result = {"document_id": doc.name(), "image_id": doc.name(), **node_info(node, doc)}
""",
            OPACITY=str(int(round(_opacity(opacity) / 100.0 * 255))),
            COLOR=_lit(_color(color_hex)),
            X=str(_coord(x, "x")), Y=str(_coord(y, "y")),
            W=str(_dim(width, "width")), H=str(_dim(height, "height")),
        )
    )
    return json.dumps(_krita_exec(code))


@mcp.tool()
def krita_draw_line(
    x1: int, y1: int, x2: int, y2: int,
    color_hex: str = "#000000", brush_size: float = 5.0,
    document: str = None, layer_name: str = None, new_layer_name: str = "Drawing",
) -> str:
    """
    Paint a straight brush stroke in Krita.

    Paints on the named layer if `layer_name` given, else on a new paint
    layer `new_layer_name`. Coordinates are document coordinates.
    """
    if not 0 < float(brush_size) <= 1000:
        raise ValueError(f"brush_size must be 0..1000, got {brush_size}")
    if layer_name is not None:
        layer_code = (
            f"doc = get_document({_lit(_doc_ref(document))})\n"
            f"node = get_layer(doc, {_lit(_doc_ref(layer_name))})\n"
        )
    else:
        layer_code = (
            f"doc = get_document({_lit(_doc_ref(document))})\n"
            + _krita_new_layer_code(_lit(new_layer_name))
        )
    code = layer_code + _fill(
        """
paint_polyline(doc, node, [(float(__X1__), float(__Y1__)), (float(__X2__), float(__Y2__))], __COLOR__, __SIZE__)
result = {"document_id": doc.name(), "image_id": doc.name(), **node_info(node, doc)}
""",
        COLOR=_lit(_color(color_hex)), SIZE=repr(float(brush_size)),
        X1=str(_coord(x1, "x1")), Y1=str(_coord(y1, "y1")),
        X2=str(_coord(x2, "x2")), Y2=str(_coord(y2, "y2")),
    )
    return json.dumps(_krita_exec(code))


@mcp.tool()
def krita_set_layer_properties(
    layer_name: str,
    document: str = None,
    name: str = None,
    opacity: float = None,
    visible: bool = None,
) -> str:
    """Update a Krita node's name/opacity (0..100)/visibility; only provided fields change."""
    code = _fill(
        """
doc = get_document(__DOC__)
node = get_layer(doc, __LAYER__)
if __NAME__ is not None:
    node.setName(__NAME__)
if __OPACITY__ is not None:
    node.setOpacity(__OPACITY__)
if __VISIBLE__ is not None:
    node.setVisible(__VISIBLE__)
result = {"document_id": doc.name(), "image_id": doc.name(), **node_info(node, doc)}
""",
        DOC=_lit(_doc_ref(document)), LAYER=_lit(_doc_ref(layer_name)),
        NAME=_lit(name),
        OPACITY=str(int(round(_opacity(opacity) / 100.0 * 255))) if opacity is not None else "None",
        VISIBLE=_lit(visible),
    )
    return json.dumps(_krita_exec(code))


@mcp.tool()
def krita_duplicate_layer(layer_name: str, document: str = None) -> str:
    """Duplicate a Krita node (copy inserted above the original)."""
    code = _fill(
        """
doc = get_document(__DOC__)
node = get_layer(doc, __LAYER__)
copy = node.duplicate()
try:
    parent = node.parentNode()
except Exception:
    parent = None
if parent is None:
    parent = doc.rootNode()
parent.addChildNode(copy, node)
result = {"document_id": doc.name(), "image_id": doc.name(), **node_info(copy, doc)}
""",
        DOC=_lit(_doc_ref(document)), LAYER=_lit(_doc_ref(layer_name)),
    )
    return json.dumps(_krita_exec(code))


@mcp.tool()
def krita_delete_layer(layer_name: str, document: str = None) -> str:
    """Delete a Krita node by name."""
    code = _fill(
        """
doc = get_document(__DOC__)
node = get_layer(doc, __LAYER__)
try:
    parent = node.parentNode()
except Exception:
    parent = None
if parent is None:
    parent = doc.rootNode()
removed = parent.removeChildNode(node)
if not removed:
    raise RuntimeError("removeChildNode failed; parent methods: " + str([m for m in dir(parent) if "remove" in m.lower() or "delete" in m.lower()]))
result = {"document_id": doc.name(), "image_id": doc.name(), "deleted_layer": __LAYER__}
""",
        DOC=_lit(_doc_ref(document)), LAYER=_lit(_doc_ref(layer_name)),
    )
    return json.dumps(_krita_exec(code))


@mcp.tool()
def krita_resize_image(width: int, height: int, document: str = None) -> str:
    """Scale a Krita document (all layers) to width x height."""
    code = _fill(
        """
doc = get_document(__DOC__)
try:
    xr = doc.xResolution()
except Exception:
    xr = 72.0
try:
    yr = doc.yResolution()
except Exception:
    yr = 72.0
doc.scaleImage(__W__, __H__, xr, yr, "Bilinear")
result = document_info(doc)
""",
        DOC=_lit(_doc_ref(document)),
        W=str(_dim(width, "width")), H=str(_dim(height, "height")),
    )
    return json.dumps(_krita_exec(code))


@mcp.tool()
def krita_rotate_image(degrees: float, document: str = None) -> str:
    """Rotate a Krita document by any angle in degrees (positive = clockwise)."""
    if not -360.0 <= float(degrees) <= 360.0:
        raise ValueError(f"degrees must be -360..360, got {degrees}")
    code = _fill(
        """
doc = get_document(__DOC__)
doc.rotateImage(math.radians(__DEG__))
result = document_info(doc)
""",
        DOC=_lit(_doc_ref(document)), DEG=repr(float(degrees)),
    )
    return json.dumps(_krita_exec(code))


@mcp.tool()
def krita_crop_image(x: int, y: int, width: int, height: int, document: str = None) -> str:
    """
    Crop a Krita document to width x height at offset (x, y).

    Uses the document crop API when the running Krita version exposes one;
    otherwise returns an error listing the available crop-related methods.
    """
    code = _fill(
        """
doc = get_document(__DOC__)
fn = getattr(doc, "crop", None) or getattr(doc, "cropImage", None)
if fn is None:
    raise RuntimeError("This Krita version exposes no document crop method; candidates: " + str([m for m in dir(doc) if "crop" in m.lower() or "canvas" in m.lower()]))
fn(__X__, __Y__, __W__, __H__)
result = document_info(doc)
""",
        DOC=_lit(_doc_ref(document)),
        X=str(_coord(x, "x", minimum=0)), Y=str(_coord(y, "y", minimum=0)),
        W=str(_dim(width, "width")), H=str(_dim(height, "height")),
    )
    return json.dumps(_krita_exec(code))


@mcp.tool()
def krita_flip_image(orientation: str = "horizontal", document: str = None) -> str:
    """Flip a Krita document horizontally or vertically (paint layers' pixels; vector/text nodes untouched)."""
    if orientation not in ("horizontal", "vertical"):
        raise ValueError(f"orientation must be 'horizontal' or 'vertical', got {orientation!r}")
    code = _fill(
        """
doc = get_document(__DOC__)
flip_document(doc, __HORIZ__)
result = document_info(doc)
""",
        DOC=_lit(_doc_ref(document)), HORIZ=_lit(orientation == "horizontal"),
    )
    return json.dumps(_krita_exec(code))


@mcp.tool()
def krita_save_image(path: str, document: str = None) -> str:
    """
    Export/save a Krita document to `path` (.png/.jpg flattened projection, .kra native).

    Use .kra to keep the layered document editable in Krita.
    """
    ext = os.path.splitext(path or "")[1].lower()
    if ext not in (".png", ".jpg", ".jpeg", ".kra"):
        raise ValueError(f"path must end in .png, .jpg, .jpeg or .kra, got {path!r}")
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    return json.dumps(_krita_call({
        "type": "export_image",
        "path": os.path.abspath(path),
        "document": _doc_ref(document),
    }))


@mcp.tool()
def krita_export_layer(path: str, document: str = None, layer_name: str = None) -> str:
    """Export one Krita node (default: active node) to `path` (.png/.jpg/.jpeg) at document size."""
    ext = os.path.splitext(path or "")[1].lower()
    if ext not in (".png", ".jpg", ".jpeg"):
        raise ValueError(f"path must end in .png, .jpg or .jpeg, got {path!r}")
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    return json.dumps(_krita_call({
        "type": "export_layer",
        "path": os.path.abspath(path),
        "document": _doc_ref(document),
        "layer": _doc_ref(layer_name),
    }))


@mcp.tool()
def krita_paint_strokes(
    points: list,
    color_hex: str = "#000000",
    brush_size: float = 5.0,
    brush: str = "round",
    opacity: float = 100.0,
    document: str = None,
    layer_name: str = None,
    new_layer_name: str = "Drawing",
    engine: str = "pixel",
    preset_name: str = None,
    pressure: float = 1.0,
) -> str:
    """
    Paint a freehand polyline in Krita.

    `points` is a list of [x, y] pairs (at least 2). `opacity` is 0..100.
    Paints on the named layer if `layer_name` given, else on a new paint
    layer `new_layer_name`.

    Engines:
    - "pixel" (default): simulated dab patterns blended into the layer's
      pixels — `brush` is round (soft), flat (hard), chalk (grainy), or
      splatter (speckled).
    - "native": Krita's real brush engine via Node.paintLine with the
      active paintop preset (optionally selected by `preset_name`, see
      krita_list_brush_presets), size from `brush_size`, and per-segment
      `pressure` (0..1). Colour is applied via the view foreground.
    """
    if not isinstance(points, (list, tuple)) or len(points) < 2:
        raise ValueError("points must be a list of at least 2 [x, y] pairs")
    pts = []
    for p in points:
        if not isinstance(p, (list, tuple)) or len(p) != 2:
            raise ValueError(f"each point must be an [x, y] pair, got {p!r}")
        pts.append((float(_coord(p[0], "x")), float(_coord(p[1], "y"))))
    if brush not in ("round", "flat", "chalk", "splatter"):
        raise ValueError(f"brush must be round/flat/chalk/splatter, got {brush!r}")
    if engine not in ("pixel", "native"):
        raise ValueError(f"engine must be 'pixel' or 'native', got {engine!r}")
    if not 0.0 <= float(pressure) <= 1.0:
        raise ValueError(f"pressure must be 0..1, got {pressure}")
    if not 0 < float(brush_size) <= 1000:
        raise ValueError(f"brush_size must be 0..1000, got {brush_size}")
    if layer_name is not None:
        layer_code = (
            f"doc = get_document({_lit(_doc_ref(document))})\n"
            f"node = get_layer(doc, {_lit(_doc_ref(layer_name))})\n"
        )
    else:
        layer_code = (
            f"doc = get_document({_lit(_doc_ref(document))})\n"
            + _krita_new_layer_code(_lit(new_layer_name))
        )
    if engine == "native":
        code = layer_code + _fill(
            """
view = Krita.instance().activeWindow().activeView()
if view is None:
    raise RuntimeError("No active Krita view for native painting (open a document window first)")
if __PRESET__:
    _res = Krita.instance().resources("preset") or {}
    if __PRESET__ not in _res:
        raise RuntimeError(f"Unknown brush preset {__PRESET__!r}; sample: {sorted(_res.keys())[:10]}")
    view.setCurrentBrushPreset(_res[__PRESET__])
view.setBrushSize(__SIZE__)
try:
    view.setEraserMode(False)
except Exception:
    pass
for _i in range(len(__PTS__) - 1):
    paint_native_line(doc, node, __PTS__[_i], __PTS__[_i + 1], __COLOR__, __PRESSURE__)
doc.refreshProjection()
try:
    _preset_now = view.currentBrushPreset().name()
except Exception:
    _preset_now = __PRESET__
result = {"document_id": doc.name(), "image_id": doc.name(), **node_info(node, doc), "engine": "native", "preset": _preset_now, "points": __NPOINTS__}
""",
            PRESET=_lit(preset_name), SIZE=repr(float(brush_size)),
            PTS=repr(pts), COLOR=_lit(_color(color_hex)),
            PRESSURE=repr(float(pressure)), NPOINTS=str(len(pts)),
        )
        return json.dumps(_krita_exec(code))
    code = layer_code + _fill(
        """
paint_polyline(doc, node, __PTS__, __COLOR__, __SIZE__, __BRUSH__, __OPACITY__)
result = {"document_id": doc.name(), "image_id": doc.name(), **node_info(node, doc), "brush": __BRUSH__, "points": __NPOINTS__}
""",
        PTS=repr(pts), COLOR=_lit(_color(color_hex)),
        SIZE=repr(float(brush_size)), BRUSH=_lit(brush),
        OPACITY=repr(_opacity(opacity) / 100.0), NPOINTS=str(len(pts)),
    )
    return json.dumps(_krita_exec(code))


@mcp.tool()
def krita_list_brush_presets() -> str:
    """List Krita's named paintop presets (and the current one). Names can be passed to krita_set_brush_preset."""
    return json.dumps(_krita_call({"type": "list_brush_presets"}))


@mcp.tool()
def krita_set_brush_preset(name: str) -> str:
    """Select a Krita paintop preset by name for interactive painting (see krita_list_brush_presets)."""
    if not name or not str(name).strip():
        raise ValueError("preset name must not be empty")
    return json.dumps(_krita_call({"type": "set_brush_preset", "name": str(name)}))


@mcp.tool()
def krita_create_animation(
    width: int,
    height: int,
    fps: int = 12,
    frame_count: int = 24,
    background_hex: str = "#ffffff",
    name: str = "Animation",
) -> str:
    """
    Create a new animated Krita document: paint layer with animation
    enabled, frame rate set, playback range 0..frame_count-1.

    Populate frames with krita_import_frames (Krita's Python API has no
    per-frame paint/keyframe creation; importAnimation is the supported
    path), then krita_export_frames / krita_save_image (.kra) to keep it.
    """
    w, h = _dim(width, "width"), _dim(height, "height")
    fps = int(fps)
    frame_count = int(frame_count)
    if not 1 <= fps <= 120:
        raise ValueError(f"fps must be 1..120, got {fps}")
    if not 1 <= frame_count <= 10000:
        raise ValueError(f"frame_count must be 1..10000, got {frame_count}")
    code = _fill(
        """
doc = Krita.instance().createDocument(__W__, __H__, __NAME__, "RGBA", "U8", "sRGB built-in", 72.0)
if doc is None:
    raise RuntimeError("Krita createDocument returned None")
show_document(doc)
doc.setFramesPerSecond(__FPS__)
doc.setPlayBackRange(0, __FRAMES__)
nodes = doc.topLevelNodes()
if nodes:
    node = nodes[0]
    node.setName("Animation")
else:
    node = doc.createNode("Animation", "paintlayer")
    doc.rootNode().addChildNode(node, None)
try:
    doc.setActiveNode(node)
except Exception:
    pass
node.enableAnimation()
fill_layer(doc, node, __COLOR__)
result = {"document_id": doc.name(), "image_id": doc.name(), "name": doc.name(), "fps": doc.framesPerSecond(), "playback": [doc.playBackStartTime(), doc.playBackEndTime()], "frames": __FRAMES__, "layer": node.name()}
""",
        W=str(w), H=str(h), NAME=_lit(name), FPS=str(fps),
        FRAMES=str(frame_count), COLOR=_lit(_color(background_hex)),
    )
    return json.dumps(_krita_exec(code))


@mcp.tool()
def krita_import_frames(frame_paths: list, document: str = None, first_frame: int = 0, step: int = 1) -> str:
    """
    Import a PNG image sequence as animation frames into a document
    (default: active), starting at `first_frame` with `step` spacing.
    Uses Krita's Document.importAnimation; returns the animated layer
    name and the keyframe times that landed.
    """
    if not isinstance(frame_paths, (list, tuple)) or not frame_paths:
        raise ValueError("frame_paths must be a non-empty list of image files")
    paths = [_existing_file(p, "frame_paths entry") for p in frame_paths]
    if int(step) < 1:
        raise ValueError(f"step must be >= 1, got {step}")
    return json.dumps(_krita_call({
        "type": "import_animation_frames", "paths": paths,
        "document": _doc_ref(document),
        "first_frame": int(first_frame), "step": int(step),
    }))


@mcp.tool()
def krita_export_frames(output_dir: str, document: str = None, first_frame: int = 0, last_frame: int = None) -> str:
    """
    Export animation frames of a Krita document as frame_XXXX.png files
    into `output_dir` (default range: the playback range). Returns the paths.
    """
    if not output_dir:
        raise ValueError("output_dir must not be empty")
    out_dir = os.path.abspath(output_dir)
    os.makedirs(out_dir, exist_ok=True)
    return json.dumps(_krita_call({
        "type": "export_animation_frames", "output_dir": out_dir,
        "document": _doc_ref(document),
        "first_frame": int(first_frame),
        "last_frame": int(last_frame) if last_frame is not None else None,
    }))


@mcp.tool()
def krita_animation_info(document: str = None) -> str:
    """Report a Krita document's fps, playback range, current time, and per-layer keyframe times."""
    code = _fill(
        """
doc = get_document(__DOC__)
_start, _end = doc.playBackStartTime(), doc.playBackEndTime()
_info = document_info(doc)
_anim = []
for _li in _info["layers"]:
    _n = get_layer(doc, _li["name"])
    if _n.animated():
        _anim.append({"name": _li["name"], "keyframe_times": [t for t in range(_start, _end + 1) if _n.hasKeyframeAtTime(t)]})
_anim.sort(key=lambda a: -len(a["keyframe_times"]))
result = {"document": doc.name(), "image_id": doc.name(), "fps": doc.framesPerSecond(), "playback": [_start, _end], "current_time": doc.currentTime(), "animated_layers": _anim}
""",
        DOC=_lit(_doc_ref(document)),
    )
    return json.dumps(_krita_exec(code))


@mcp.tool()
def krita_create_bouncing_ball_animation(
    width: int = 800,
    height: int = 600,
    fps: int = 12,
    frames: int = 24,
    ball_color: str = "#ff5533",
    background_hex: str = "#aee2ff",
    ground_hex: str = "#5da85f",
    name: str = "BouncingBall",
    save_kra: str = None,
) -> str:
    """
    End-to-end animation example: render a bouncing-ball sequence in
    Krita (temporary document repainted per frame), import it as real
    animation frames into a new animated document, and optionally save
    it as .kra. The animated document is left open; frame PNGs are kept
    in a temp directory (paths returned).
    """
    w, h = _dim(width, "width"), _dim(height, "height")
    fps, frames = int(fps), int(frames)
    if not 1 <= fps <= 120:
        raise ValueError(f"fps must be 1..120, got {fps}")
    if not 2 <= frames <= 500:
        raise ValueError(f"frames must be 2..500, got {frames}")
    bg_c = _color(background_hex, "background_hex")
    ball_c = _color(ball_color, "ball_color")
    ground_c = _color(ground_hex, "ground_hex")
    shadow_c = "#%02x%02x%02x" % tuple(int(int(ground_c[i:i + 2], 16) * 0.65) for i in (1, 3, 5))

    tmp_name = f"{name}_frames_tmp"
    created = json.loads(krita_create_canvas(w, h, bg_c, name=tmp_name))
    if created.get("status") != "ok":
        raise RuntimeError(f"temp document creation failed: {created}")
    tmp_doc = created["result"]["name"]

    frame_dir = f"/tmp/krita_anim_{os.getpid()}_{name}"
    os.makedirs(frame_dir, exist_ok=True)
    frame_paths = []
    ground_y = h - 90
    ball_r = max(12, min(w, h) // 14)
    cx = w // 2
    try:
        for i in range(frames):
            t = i / (frames - 1)
            bounce = abs(math.sin(t * math.pi * 3))
            cy = int(ground_y - ball_r - bounce * (h // 3))
            shadow_w = int(ball_r * 2.6 - bounce * ball_r * 1.4)
            code = _fill(
                """
doc = get_document(__DOC__)
node = get_layer(doc, "Background")
fill_layer(doc, node, __BG__)
fill_rect(doc, node, 0, __GY__, __W__, __GH__, __GROUND__)
fill_ellipse(doc, node, __SX__, __SY__, __SW__, __SH__, __SHADOW__)
fill_ellipse(doc, node, __BX__, __BY__, __BD__, __BD__, __BALL__)
fill_ellipse(doc, node, __HX__, __HY__, __HS__, __HS__, "#ffffff")
result = {"frame": __I__}
""",
                DOC=_lit(tmp_doc), BG=_lit(bg_c), GY=str(ground_y), W=str(w),
                GH=str(h - ground_y), GROUND=_lit(ground_c),
                SX=str(cx - shadow_w // 2), SY=str(ground_y + ball_r // 3),
                SW=str(shadow_w), SH=str(max(8, shadow_w // 5)), SHADOW=_lit(shadow_c),
                BX=str(cx - ball_r), BY=str(cy - ball_r), BD=str(ball_r * 2), BALL=_lit(ball_c),
                HX=str(cx - ball_r // 2), HY=str(cy - ball_r // 2), HS=str(ball_r), I=str(i),
            )
            resp = _krita_exec(code)
            if resp.get("status") != "ok":
                raise RuntimeError(f"frame {i} paint failed: {resp.get('error', resp)}")
            frame_path = os.path.join(frame_dir, f"frame_{i:04d}.png")
            saved = json.loads(krita_save_image(frame_path, document=tmp_doc))
            if saved.get("status") != "ok":
                raise RuntimeError(f"frame {i} save failed: {saved}")
            frame_paths.append(frame_path)
    finally:
        krita_close_image(document=tmp_doc)

    anim = json.loads(krita_create_animation(w, h, fps=fps, frame_count=frames,
                                              background_hex=bg_c, name=name))
    if anim.get("status") != "ok":
        raise RuntimeError(f"animation document creation failed: {anim}")
    final_doc = anim["result"]["name"]
    imported = json.loads(krita_import_frames(frame_paths, document=final_doc))
    if imported.get("status") != "ok":
        raise RuntimeError(f"frame import failed: {imported}")
    kra_path = None
    if save_kra:
        kra_path = os.path.abspath(save_kra)
        os.makedirs(os.path.dirname(kra_path), exist_ok=True)
        saved_kra = json.loads(krita_save_image(kra_path, document=final_doc))
        if saved_kra.get("status") != "ok":
            raise RuntimeError(f"save .kra failed: {saved_kra}")
    return json.dumps({
        "status": "ok", "document": final_doc, "image_id": final_doc,
        "fps": fps, "frames": frames, "frame_dir": frame_dir,
        "frame_paths": frame_paths, "kra": kra_path,
        "import": imported.get("result"),
    })


@mcp.tool()
def krita_erase_strokes(
    points: list,
    brush_size: float = 20.0,
    opacity: float = 100.0,
    document: str = None,
    layer_name: str = None,
    new_layer_name: str = "Eraser",
) -> str:
    """
    Erase along a polyline in Krita (pixel destination-out erasure).

    `points` is a list of [x, y] pairs (at least 2). `opacity` 0..100
    scales erasure strength. Paints on `layer_name` if given, else a
    new paint layer. Note: Krita's native eraser mode/presets do not
    apply to the programmatic paintLine API (probed live: it paints
    the foreground colour instead of erasing), so erasure is done by
    reducing pixel alpha in the bridge.
    """
    if not isinstance(points, (list, tuple)) or len(points) < 2:
        raise ValueError("points must be a list of at least 2 [x, y] pairs")
    pts = []
    for p in points:
        if not isinstance(p, (list, tuple)) or len(p) != 2:
            raise ValueError(f"each point must be an [x, y] pair, got {p!r}")
        pts.append((float(_coord(p[0], "x")), float(_coord(p[1], "y"))))
    if not 0 < float(brush_size) <= 1000:
        raise ValueError(f"brush_size must be 0..1000, got {brush_size}")
    opacity = _opacity(opacity)
    if layer_name is not None:
        layer_code = (
            f"doc = get_document({_lit(_doc_ref(document))})\n"
            f"node = get_layer(doc, {_lit(_doc_ref(layer_name))})\n"
        )
    else:
        layer_code = (
            f"doc = get_document({_lit(_doc_ref(document))})\n"
            + _krita_new_layer_code(_lit(new_layer_name))
        )
    code = layer_code + _fill(
        """
erase_polyline(doc, node, __PTS__, __SIZE__, __OPACITY__)
result = {"document_id": doc.name(), "image_id": doc.name(), **node_info(node, doc), "engine": "pixel", "points": __NPOINTS__}
""",
        PTS=repr(pts), SIZE=repr(float(brush_size)),
        OPACITY=repr(opacity / 100.0), NPOINTS=str(len(pts)),
    )
    return json.dumps(_krita_exec(code))


@mcp.tool()
def krita_close_image(document: str = None) -> str:
    """Close a Krita document (default: active). Unsaved changes may be discarded depending on Krita's API."""
    code = _fill(
        """
doc = get_document(__DOC__)
info = {"closed_document": doc.name(), "image_id": doc.name()}
try:
    doc.setModified(False)  # avoid Krita's modal save-changes dialog on close()
except Exception:
    pass
closed = False
inst = Krita.instance()
if hasattr(inst, "closeDocument"):
    closed = inst.closeDocument(doc)
elif hasattr(doc, "close"):
    closed = doc.close()
if not closed:
    raise RuntimeError("closing failed/unavailable; close-related methods: " + str([m for m in dir(inst) if "clos" in m.lower()] + [m for m in dir(doc) if "clos" in m.lower()]))
result = info
""",
        DOC=_lit(_doc_ref(document)),
    )
    return json.dumps(_krita_exec(code))


def main():
    mcp.run()


if __name__ == "__main__":
    main()
