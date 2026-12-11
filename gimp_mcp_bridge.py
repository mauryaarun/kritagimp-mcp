#!/usr/bin/env python3
"""GIMP 3 plug-in: TCP bridge that lets the MCP server drive GIMP.

Install: copy this file into ~/.config/GIMP/3.2/plug-ins/gimp_mcp_bridge/
(or run ./install_bridge.sh), restart GIMP, then start it from
Tools > MCP > Start MCP Socket Server.

Protocol (v1): one request per connection, framed as a 4-byte big-endian
length prefix followed by that many bytes of UTF-8 JSON. Replies use the
same framing. Socket reads are buffered per client on GLib's main loop,
so partial/large payloads (>64 KiB) work and the UI is not blocked while
waiting for data; command execution itself runs on the main thread (as
the GIMP API requires) and blocks the UI only for its duration.
"""
import contextlib
import io
import json
import logging
import math
import os
import socket
import struct
import sys
import tempfile
import traceback

import gi

gi.require_version("Gimp", "3.0")
gi.require_version("GimpUi", "3.0")
gi.require_version("Gegl", "0.4")
from gi.repository import Gegl, Gio, Gimp, GimpUi, GLib, GObject  # noqa: E402

HOST = os.environ.get("GIMP_MCP_HOST", "127.0.0.1")
PORT = int(os.environ.get("GIMP_MCP_PORT", "9877"))
BRIDGE_VERSION = "2.0"
PROTOCOL = 1
MAX_PAYLOAD = 64 * 1024 * 1024
_HEADER = struct.Struct(">I")

try:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        handlers=[
            logging.StreamHandler(sys.stderr),
            logging.FileHandler(os.path.join(tempfile.gettempdir(), "gimp_mcp_bridge.log")),
        ],
    )
except Exception:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("gimp-mcp-bridge")


# --- helpers exposed to exec_python code -----------------------------------

def get_image(image_id=None):
    """Return the image with `image_id`, or the first open image."""
    images = Gimp.get_images() or []
    if not images:
        raise RuntimeError("No image open in GIMP")
    if image_id is None:
        return images[0]
    for img in images:
        if img.get_id() == image_id:
            return img
    raise RuntimeError(f"No image with id {image_id}; open images: {[i.get_id() for i in images]}")


def _walk_layers(img):
    out = []

    def walk(layers):
        for layer in layers or []:
            out.append(layer)
            walk(layer.get_children())

    walk(img.get_layers())
    return out


def get_layer(img, layer_id=None):
    """Return layer `layer_id` of `img` (searching groups), or its top layer."""
    if layer_id is None:
        layers = img.get_layers() or []
        if not layers:
            raise RuntimeError("Image has no layers")
        return layers[0]
    for layer in _walk_layers(img):
        if layer.get_id() == layer_id:
            return layer
    raise RuntimeError(f"No layer with id {layer_id} in image {img.get_id()}")


def layer_info(layer):
    _ok, offx, offy = layer.get_offsets()
    return {
        "layer_id": layer.get_id(),
        "name": layer.get_name(),
        "width": layer.get_width(),
        "height": layer.get_height(),
        "x": offx,
        "y": offy,
        "opacity": layer.get_opacity(),
        "mode": layer.get_mode().name,
        "visible": layer.get_visible(),
        "is_text_layer": bool(layer.is_text_layer()),
    }


def image_info(img):
    info = {
        "image_id": img.get_id(),
        "name": img.get_name(),
        "width": img.get_width(),
        "height": img.get_height(),
        "layers": [layer_info(layer) for layer in _walk_layers(img)],
    }
    try:
        f = img.get_file()
        info["file"] = f.get_path() if f else None
    except Exception:
        info["file"] = None
    return info


# Displays this bridge created, by image id. GIMP 3.2's Python API offers
# no way to enumerate displays or map one to its image, and Image.delete()
# refuses while a display exists -- so close_image() needs this registry.
_DISPLAYS = {}


def show_image(img):
    """Best-effort: open a display for `img` (fails harmlessly in batch mode)."""
    try:
        disp = Gimp.Display.new(img)
    except Exception:
        log.debug("No display for image %s (batch mode?)", img.get_id(), exc_info=True)
        return
    if disp is not None:
        _DISPLAYS[img.get_id()] = disp


def _image_gone(image_id):
    return image_id not in {i.get_id() for i in (Gimp.get_images() or [])}


def close_image(img):
    """Delete `img`'s bridge-created display (if any), then the image itself.

    Display deletion completes asynchronously on the main loop (the image
    vanishes a tick later), so pump pending events and verify membership
    instead of trusting Image.delete()'s immediate return value.
    """
    image_id = img.get_id()
    disp = _DISPLAYS.pop(image_id, None)
    if disp is not None:
        disp.delete()
    ctx = GLib.MainContext.default()
    for _ in range(100):
        if _image_gone(image_id):
            return True
        if not ctx.pending():
            break
        ctx.iteration(False)
    if _image_gone(image_id):
        return True
    if img.delete() and _image_gone(image_id):
        return True
    raise RuntimeError(
        f"Image {image_id} could not be closed; it may have a display "
        "not created by this bridge (close its window in GIMP instead)"
    )


def _serializable(value):
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, (list, tuple)):
        return [_serializable(v) for v in value]
    if isinstance(value, dict):
        return {str(k): _serializable(v) for k, v in value.items()}
    return str(value)


# --- export -----------------------------------------------------------------

def _export_image(img, out_path, flatten=True):
    """Save/export `img` to `out_path` without mutating the user's image."""
    ext = os.path.splitext(out_path)[1].lower()
    out_dir = os.path.dirname(os.path.abspath(out_path))
    os.makedirs(out_dir, exist_ok=True)
    file = Gio.File.new_for_path(out_path)

    if ext == ".xcf" and not flatten:
        if not Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, img, file):
            raise RuntimeError(f"file_save failed for {out_path}")
        return

    work = img.duplicate()
    try:
        if flatten and work.get_layers():
            work.flatten()
        saved = False
        try:
            saved = bool(Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, work, file))
        except Exception:
            log.warning("file_save failed, trying PDB fallback", exc_info=True)
        if not saved or not os.path.isfile(out_path) or os.path.getsize(out_path) == 0:
            if ext != ".png":
                raise RuntimeError(f"Export failed for {out_path}")
            pdb = Gimp.get_pdb()
            proc = pdb.lookup_procedure("file-png-save") if pdb else None
            if not proc:
                raise RuntimeError("file_save and file-png-save both unavailable")
            cfg = proc.create_config()
            cfg.set_property("run-mode", Gimp.RunMode.NONINTERACTIVE)
            cfg.set_property("image", work)
            cfg.set_property("file", file)
            layers = work.get_layers()
            cfg.set_property("num-drawables", len(layers))
            cfg.set_property("drawables", Gimp.ObjectArray.new(Gimp.Drawable, layers, False))
            cfg.set_property("interlace", False)
            cfg.set_property("compression", 9)
            cfg.set_property("save-background-color", False)
            cfg.set_property("save-layer-offset", False)
            cfg.set_property("save-transparent-pixels", True)
            result = proc.run(cfg)
            if result.index(0) != Gimp.PDBStatusType.SUCCESS:
                raise RuntimeError(f"file-png-save failed: {result.index(0)}")
    finally:
        work.delete()


def _export_preview(payload):
    img = get_image(payload.get("image_id"))
    out_path = os.path.join(
        tempfile.gettempdir(), f"gimp_mcp_preview_{os.getpid()}_{id(img)}.png"
    )
    max_dim = payload.get("max_dimension")
    work = None
    try:
        src = img
        if max_dim and max(img.get_width(), img.get_height()) > int(max_dim):
            work = img.duplicate()
            scale = int(max_dim) / max(img.get_width(), img.get_height())
            work.scale(max(1, int(img.get_width() * scale)), max(1, int(img.get_height() * scale)))
            src = work
        _export_image(src, out_path, flatten=True)
    finally:
        if work is not None:
            work.delete()
    return {
        "status": "ok",
        "path": out_path,
        "width": img.get_width(),
        "height": img.get_height(),
        "image_id": img.get_id(),
        "size_bytes": os.path.getsize(out_path),
    }


# --- command dispatch --------------------------------------------------------

def _execute_command(payload):
    if not isinstance(payload, dict):
        return {"status": "error", "error": "Payload must be a JSON object"}
    cmd_type = payload.get("type")

    if cmd_type == "ping":
        return {
            "status": "ok",
            "version": BRIDGE_VERSION,
            "protocol": PROTOCOL,
            "images_open": len(Gimp.get_images() or []),
        }

    if cmd_type == "exec_python":
        code = payload.get("code") or ""
        if not code.strip():
            return {"status": "error", "error": "Empty code"}
        ns = {
            "Gimp": Gimp,
            "GimpUi": GimpUi,
            "Gegl": Gegl,
            "Gio": Gio,
            "GLib": GLib,
            "math": math,
            "json": json,
            "result": None,
            "get_image": get_image,
            "get_layer": get_layer,
            "show_image": show_image,
            "close_image": close_image,
            "image_info": image_info,
            "layer_info": layer_info,
        }
        captured = io.StringIO()
        with contextlib.redirect_stdout(captured):
            exec(compile(code, "<gimp-mcp>", "exec"), ns)
        Gimp.displays_flush()
        resp = {"status": "ok", "result": _serializable(ns.get("result"))}
        out = captured.getvalue().strip()
        if out:
            resp["stdout"] = out
        return resp

    if cmd_type == "list_images":
        image_id = payload.get("image_id")
        if image_id is None:
            return {"status": "ok", "result": [image_info(i) for i in (Gimp.get_images() or [])]}
        return {"status": "ok", "result": image_info(get_image(image_id))}

    if cmd_type == "export_preview":
        return _export_preview(payload)

    if cmd_type == "export_image":
        out_path = payload.get("path") or ""
        if not out_path:
            return {"status": "error", "error": "export_image requires 'path'"}
        img = get_image(payload.get("image_id"))
        _export_image(img, out_path, flatten=bool(payload.get("flatten", True)))
        return {
            "status": "ok",
            "path": out_path,
            "image_id": img.get_id(),
            "size_bytes": os.path.getsize(out_path),
        }

    return {"status": "error", "error": f"Unknown command: {cmd_type}"}


def _handle_frame(body):
    try:
        return _execute_command(json.loads(body.decode("utf-8")))
    except Exception:
        return {"status": "error", "error": traceback.format_exc()}


# --- plug-in -----------------------------------------------------------------

class GimpMcpBridge(Gimp.PlugIn):
    def do_query_procedures(self):
        return ["plug-in-mcp-server"]

    def do_set_i18n(self, procname):
        return True, "gimp30-python", None

    def do_create_procedure(self, name):
        procedure = Gimp.Procedure.new(
            self, name, Gimp.PDBProcType.PLUGIN, self.run, None
        )
        procedure.set_menu_label("Start MCP Socket Server")
        procedure.add_menu_path("<Image>/Tools/MCP")
        procedure.set_documentation(
            "Starts a local TCP bridge for LLM MCP control",
            f"Exposes GIMP 3 Python API over {HOST}:{PORT} (protocol v{PROTOCOL})",
            name,
        )
        procedure.set_attribution("Local", "Local", "2026")
        # Required: <Image> procedures need the standard run-mode argument,
        # otherwise GIMP 3.2 rejects the menu registration outright.
        procedure.add_enum_argument(
            "run-mode", "Run mode", "The run mode", Gimp.RunMode,
            Gimp.RunMode.NONINTERACTIVE, GObject.ParamFlags.READWRITE,
        )
        return procedure

    def run(self, procedure, config, data):
        Gegl.init(None)
        if getattr(self, "_server_sock", None) is not None:
            log.warning("MCP socket server already running on %s:%s", HOST, PORT)
            return procedure.new_return_values(Gimp.PDBStatusType.SUCCESS, GLib.Error())

        self._clients = {}
        self._in_command = False
        server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            server_sock.bind((HOST, PORT))
        except OSError as e:
            log.error("Cannot bind %s:%s: %s", HOST, PORT, e)
            return procedure.new_return_values(
                Gimp.PDBStatusType.EXECUTION_ERROR, GLib.Error(str(e))
            )
        server_sock.listen(5)
        server_sock.setblocking(False)
        self._server_sock = server_sock
        GLib.io_add_watch(server_sock.fileno(), GLib.IOCondition.IN, self._on_accept)
        log.info("GIMP MCP bridge v%s listening on %s:%s", BRIDGE_VERSION, HOST, PORT)

        # Keep plug-in alive until GIMP closes; watches above dispatch on
        # this loop so the UI stays responsive between requests.
        self.main_loop = GLib.MainLoop()
        self.main_loop.run()
        return procedure.new_return_values(Gimp.PDBStatusType.SUCCESS, GLib.Error())

    def _on_accept(self, fd, condition):
        while True:
            try:
                conn, _addr = self._server_sock.accept()
            except BlockingIOError:
                break
            except OSError:
                log.warning("accept failed", exc_info=True)
                break
            conn.setblocking(False)
            source_id = GLib.io_add_watch(
                conn.fileno(),
                GLib.IOCondition.IN | GLib.IOCondition.HUP | GLib.IOCondition.ERR,
                self._on_client,
                conn,
            )
            self._clients[conn.fileno()] = [conn, bytearray(), source_id]
        return True

    def _close_client(self, conn):
        entry = self._clients.pop(conn.fileno(), None)
        if entry:
            GLib.source_remove(entry[2])
        try:
            conn.close()
        except OSError:
            pass

    def _on_client(self, fd, condition, conn):
        try:
            return self._on_client_inner(fd, condition, conn)
        except Exception:
            # Never let an exception escape a GLib callback: it strands the
            # client until its own timeout. Close so the caller errors fast.
            log.error("client handler failed", exc_info=True)
            self._close_client(conn)
            return False

    def _on_client_inner(self, fd, condition, conn):
        if condition & (GLib.IOCondition.HUP | GLib.IOCondition.ERR):
            self._close_client(conn)
            return False
        if self._in_command:
            # A command is pumping the main context (see close_image);
            # defer this client (level-triggered watch refires) rather
            # than reentering command execution.
            return True
        try:
            while True:
                try:
                    chunk = conn.recv(65536)
                except BlockingIOError:
                    break
                if not chunk:
                    self._close_client(conn)
                    return False
                self._clients[fd][1] += chunk
        except OSError:
            log.warning("client recv failed", exc_info=True)
            self._close_client(conn)
            return False

        buf = self._clients[fd][1]
        if len(buf) < _HEADER.size:
            return True
        (length,) = _HEADER.unpack(bytes(buf[: _HEADER.size]))
        if length > MAX_PAYLOAD:
            response = {"status": "error", "error": f"Payload too large: {length} bytes"}
        elif len(buf) < _HEADER.size + length:
            return True  # wait for the rest of the frame
        else:
            body = bytes(buf[_HEADER.size : _HEADER.size + length])
            self._in_command = True
            try:
                response = _handle_frame(body)
            finally:
                self._in_command = False

        body = json.dumps(response).encode("utf-8")
        data = _HEADER.pack(len(body)) + body
        try:
            conn.setblocking(True)
            conn.settimeout(30)
            conn.sendall(data)
        except OSError:
            log.warning("client send failed", exc_info=True)
        self._close_client(conn)
        return False


Gimp.main(GimpMcpBridge.__gtype__, sys.argv)
