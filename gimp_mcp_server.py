"""MCP server that drives a GIMP 3 session via the socket bridge.

Autostart (default on): if a tool call finds no bridge listening, this
server launches GIMP with the bridge plug-in started, waits for it to
listen, and retries the call. GIMP uses $DISPLAY when set, otherwise a
private Xvfb. Disable with GIMP_MCP_AUTOSTART=0. The plug-in must be
installed (./install_bridge.sh). See README.md.

Env: GIMP_MCP_HOST (127.0.0.1), GIMP_MCP_PORT (9877),
GIMP_MCP_TIMEOUT (seconds, 120), GIMP_MCP_AUTOSTART (1),
GIMP_MCP_AUTOSTART_TIMEOUT (seconds, 60), GIMP_MCP_GIMP_BIN (gimp).
The port must match the bridge's.

Protocol: 4-byte big-endian length prefix + UTF-8 JSON, one request per
connection (implemented in gimp_mcp_bridge.py).
"""
import base64
import json
import logging
import os
import re
import shutil
import socket
import struct
import subprocess
import threading
import time

log = logging.getLogger("gimp-mcp-server")

try:
    from mcp.server.fastmcp import FastMCP
except ImportError:  # mcp >= 2 renamed FastMCP to MCPServer (same tool/run API)
    from mcp.server.mcpserver import MCPServer as FastMCP
from mcp.types import ImageContent

mcp = FastMCP(
    "gimp-mcp",
    instructions=(
        "Drive the user's open GIMP 3 session. Defaults resolve to the active "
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


AUTOSTART = _env_bool("GIMP_MCP_AUTOSTART", default=True)
AUTOSTART_TIMEOUT = float(os.environ.get("GIMP_MCP_AUTOSTART_TIMEOUT", "60"))
GIMP_BIN = os.environ.get("GIMP_MCP_GIMP_BIN", "gimp")
_AUTOSTART_PIDFILE = "/tmp/gimp_mcp_autostart.json"
_autostart_lock = threading.Lock()
_autostart_proc = None


class GimpBridgeError(RuntimeError):
    pass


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


def _send_once(body: bytes) -> dict:
    sock = socket.create_connection((GIMP_HOST, GIMP_PORT), timeout=TIMEOUT)
    with sock:
        sock.settimeout(TIMEOUT)
        sock.sendall(_HEADER.pack(len(body)) + body)
        (length,) = _HEADER.unpack(_recv_exact(sock, _HEADER.size))
        if length > MAX_PAYLOAD:
            raise GimpBridgeError(f"Response too large: {length} bytes")
        return json.loads(_recv_exact(sock, length).decode("utf-8"))


def _bridge_port_open() -> bool:
    try:
        with socket.create_connection((GIMP_HOST, GIMP_PORT), timeout=1):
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


def _read_pidfile():
    try:
        with open(_AUTOSTART_PIDFILE) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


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


def _launch_gimp():
    """Start GIMP detached with the MCP bridge plug-in started; return Popen."""
    log_path = "/tmp/gimp_mcp_gimp.log"
    logf = open(log_path, "ab")
    xvfb_proc = None
    display = os.environ.get("DISPLAY") or None
    if not display:
        display = _free_display()
        if display is None or shutil.which("Xvfb") is None:
            raise GimpBridgeError(
                "Cannot autostart GIMP: no DISPLAY set and no free Xvfb display. "
                "Set DISPLAY, or start GIMP + Tools > MCP manually."
            )
        xvfb_proc = subprocess.Popen(
            ["Xvfb", display, "-screen", "0", "1280x800x24"],
            stdout=logf, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
            env=_child_env(None), start_new_session=True,
        )
        log.info("autostart: Xvfb on %s (pid %s)", display, xvfb_proc.pid)
    env = _child_env(display)
    gimp_bin = shutil.which(GIMP_BIN, path=env["PATH"]) or GIMP_BIN
    proc = subprocess.Popen(
        [gimp_bin, "--batch-interpreter=plug-in-script-fu-eval",
         "-b", "(plug-in-mcp-server RUN-NONINTERACTIVE)"],
        stdout=logf, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
        env=env, start_new_session=True,
    )
    log.info("autostart: launched %s (pid %s) on DISPLAY=%s, log %s", gimp_bin, proc.pid, display, log_path)
    try:
        with open(_AUTOSTART_PIDFILE, "w") as f:
            json.dump({"gimp_pid": proc.pid,
                       "xvfb_pid": xvfb_proc.pid if xvfb_proc else None,
                       "display": display}, f)
    except OSError:
        pass
    return proc


def _wait_for_bridge(proc) -> bool:
    """Poll until the bridge listens; a short grace covers GIMP's
    single-instance forwarding (launcher exits, running instance starts it)."""
    deadline = time.monotonic() + AUTOSTART_TIMEOUT
    exit_deadline = None
    while time.monotonic() < deadline:
        if _bridge_port_open():
            return True
        if proc is not None and proc.poll() is not None:
            if exit_deadline is None:
                exit_deadline = time.monotonic() + 5
            elif time.monotonic() > exit_deadline:
                return False
        time.sleep(0.5)
    return _bridge_port_open()


def _ensure_bridge() -> bool:
    """Autostart GIMP+bridge if needed; True when the port accepts connections."""
    global _autostart_proc
    if _bridge_port_open() or not AUTOSTART:
        return _bridge_port_open()
    with _autostart_lock:
        if _bridge_port_open():
            return True
        proc = _autostart_proc
        if proc is not None and proc.poll() is not None:
            # Remembered GIMP has exited (killed/crashed/closed); forget it
            # and fall through to a fresh launch instead of waiting on it.
            log.info("autostart: previous GIMP exited (rc=%s), relaunching", proc.poll())
            proc = _autostart_proc = None
        if proc is None:
            recorded = _read_pidfile()
            if recorded and _pid_alive(recorded.get("gimp_pid")):
                proc = None  # previous autostart still coming up; just wait
                log.info("autostart: GIMP pid %s already starting, waiting", recorded.get("gimp_pid"))
            else:
                proc = _launch_gimp()
                _autostart_proc = proc
        return _wait_for_bridge(proc)


def send_to_gimp(payload: dict) -> dict:
    body = json.dumps(payload).encode("utf-8")
    if len(body) > MAX_PAYLOAD:
        raise GimpBridgeError(f"Payload too large: {len(body)} bytes")
    try:
        return _send_once(body)
    except ConnectionRefusedError as e:
        if not AUTOSTART:
            raise GimpBridgeError(
                f"Cannot connect to GIMP bridge at {GIMP_HOST}:{GIMP_PORT} ({e}). "
                "Autostart is disabled (GIMP_MCP_AUTOSTART=0); start GIMP and run "
                "Tools > MCP > Start MCP Socket Server, or enable autostart."
            ) from e
        log.info("bridge not reachable at %s:%s, autostarting GIMP", GIMP_HOST, GIMP_PORT)
        try:
            started = _ensure_bridge()
        except GimpBridgeError:
            raise
        except Exception as autostart_error:
            raise GimpBridgeError(
                f"Cannot connect to GIMP bridge at {GIMP_HOST}:{GIMP_PORT} ({e}) and "
                f"autostart failed: {autostart_error}"
            ) from autostart_error
        if not started:
            raise GimpBridgeError(
                f"Autostarted GIMP but the bridge did not listen on {GIMP_HOST}:{GIMP_PORT} "
                f"within {AUTOSTART_TIMEOUT:.0f}s. Check /tmp/gimp_mcp_gimp.log and "
                "/tmp/gimp_mcp_bridge.log; is the plug-in installed (./install_bridge.sh)?"
            ) from e
        return _send_once(body)
    except OSError as e:
        raise GimpBridgeError(
            f"Cannot connect to GIMP bridge at {GIMP_HOST}:{GIMP_PORT} ({e}). "
            "Is GIMP running with Tools > MCP > Start MCP Socket Server started?"
        ) from e


def _call(payload: dict) -> dict:
    """send_to_gimp that returns an error dict instead of raising."""
    try:
        return send_to_gimp(payload)
    except Exception as e:  # connection, timeout, malformed reply
        return {"status": "error", "error": str(e)}


def _exec(code: str) -> dict:
    return _call({"type": "exec_python", "code": code})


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
) -> str:
    """
    Paint a straight line with the default brush.

    Draws on `layer_id` if given (coordinates are then relative to that
    layer's top-left), otherwise on a new transparent layer `layer_name`.
    """
    if not 0 < float(brush_size) <= 1000:
        raise ValueError(f"brush_size must be 0..1000, got {brush_size}")
    code = (
        f"img = get_image({_lit(_image_id(image_id))})\n"
        + _drawing_layer_code(layer_id, layer_name)
        + _fill(
            """
Gimp.context_set_foreground(Gegl.Color.new(__COLOR__))
Gimp.context_set_brush_size(__SIZE__)
Gimp.paintbrush_default(layer, [float(__X1__), float(__Y1__), float(__X2__), float(__Y2__)])
result = {"image_id": img.get_id(), **layer_info(layer)}
""",
            COLOR=_lit(_color(color_hex)), SIZE=repr(float(brush_size)),
            X1=str(_coord(x1, "x1")), Y1=str(_coord(y1, "y1")),
            X2=str(_coord(x2, "x2")), Y2=str(_coord(y2, "y2")),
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


if __name__ == "__main__":
    mcp.run()
