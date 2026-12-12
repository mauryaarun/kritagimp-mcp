"""Krita Python plug-in: TCP bridge that lets the MCP server drive Krita.

Install: copy the gimp_mcp_bridge_krita/ folder and the .desktop file into
~/.local/share/krita/pykrita/ (or run ./install_bridge.sh), restart Krita.
The socket server auto-starts when the plug-in loads (port 9878 by
default, env KRITA_MCP_HOST/KRITA_MCP_PORT to override the bridge's env).

Protocol (v1, same as the GIMP bridge): one request per connection,
framed as a 4-byte big-endian length prefix + UTF-8 JSON.

Requests are accepted on a worker thread but executed on Krita's main
(Qt) thread via a queued signal, since the Krita API is not thread-safe.
"""
import contextlib
import io
import json
import logging
import math
import os
import socket
import socketserver
import struct
import tempfile
import threading
import traceback

from krita import Extension, Krita

try:
    # Krita 5.3 here is PyQt5-based (as ai_diffusion assumes); prefer the
    # binding matching the Krita Extension base class to avoid sip type
    # clashes when defining pyqtSignal on the extension.
    from PyQt5.QtCore import QByteArray, QObject, QPoint, QPointF, QRectF, QTimer, Qt, pyqtSignal
    from PyQt5.QtGui import QColor, QImage, QPainter, QPainterPath
except ImportError:
    from PyQt6.QtCore import QByteArray, QObject, QPoint, QPointF, QRectF, QTimer, Qt, pyqtSignal
    from PyQt6.QtGui import QColor, QImage, QPainter, QPainterPath

HOST = os.environ.get("KRITA_MCP_HOST", "127.0.0.1")
PORT = int(os.environ.get("KRITA_MCP_PORT", "9878"))
BRIDGE_VERSION = "1.3"
PROTOCOL = 1
MAX_PAYLOAD = 64 * 1024 * 1024
_HEADER = struct.Struct(">I")

try:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        handlers=[
            logging.StreamHandler(),
            logging.FileHandler(os.path.join(tempfile.gettempdir(), "krita_mcp_bridge.log")),
        ],
    )
except Exception:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("krita-mcp-bridge")


# --- helpers exposed to exec_python code -----------------------------------

def _documents():
    return list(Krita.instance().documents() or [])


def get_document(document=None):
    """Return a document by name (or index), else the active document,
    else the first open document."""
    docs = _documents()
    if not docs:
        raise RuntimeError("No document open in Krita")
    if document is None:
        active = Krita.instance().activeDocument()
        if active is not None:
            for doc in docs:
                if doc is active or doc.name() == active.name():
                    return doc
        return docs[0]
    if isinstance(document, int):
        if 0 <= document < len(docs):
            return docs[document]
        raise RuntimeError(f"Document index {document} out of range; open: {[d.name() for d in docs]}")
    for doc in docs:
        if doc.name() == document:
            return doc
    raise RuntimeError(f"No document named {document!r}; open: {[d.name() for d in docs]}")


def _walk_nodes(node):
    out = []
    for child in node.childNodes() or []:
        out.append(child)
        out.extend(_walk_nodes(child))
    return out


def get_layer(doc, layer=None):
    """Return a node by name (or flattened index), else the active node,
    else the topmost paint layer."""
    nodes = _walk_nodes(doc.rootNode())
    if layer is None:
        active = None
        try:
            active = doc.activeNode()
        except Exception:
            active = None
        if active is not None:
            return active
        paints = [n for n in nodes if n.type() == "paintlayer"]
        if paints:
            return paints[-1]
        if nodes:
            return nodes[-1]
        raise RuntimeError(f"Document {doc.name()!r} has no layers")
    if isinstance(layer, int):
        if 0 <= layer < len(nodes):
            return nodes[layer]
        raise RuntimeError(f"Layer index {layer} out of range in {doc.name()!r}")
    for node in nodes:
        if node.name() == layer:
            return node
    raise RuntimeError(f"No layer named {layer!r} in {doc.name()!r}; layers: {[n.name() for n in nodes]}")


def _safe(fn, default=None):
    try:
        return fn()
    except Exception:
        return default


def node_info(node, doc=None, active_node=None):
    name = node.name()
    width = _safe(lambda: node.width())
    height = _safe(lambda: node.height())
    if (width is None or height is None) and doc is not None and _safe(lambda: node.type()) == "paintlayer":
        width, height = doc.width(), doc.height()
    return {
        "layer_id": name,
        "name": name,
        "type": _safe(lambda: node.type()),
        "width": width,
        "height": height,
        "x": _safe(lambda: node.x(), 0),
        "y": _safe(lambda: node.y(), 0),
        "opacity": round((_safe(lambda: node.opacity(), 255) or 0) / 255.0 * 100.0, 1),
        "visible": _safe(lambda: node.visible(), True),
        "selected": active_node is not None and (node is active_node or node.name() == active_node.name()),
    }


def document_info(doc):
    nodes = _walk_nodes(doc.rootNode())
    active_node = _safe(doc.activeNode)
    active_doc = _safe(lambda: Krita.instance().activeDocument())
    return {
        "document_id": doc.name(),
        "image_id": doc.name(),
        "name": doc.name(),
        "width": doc.width(),
        "height": doc.height(),
        "file": _safe(lambda: doc.fileName()) or _safe(lambda: doc.url().url()),
        "active": active_doc is not None and active_doc.name() == doc.name(),
        "active_layer": active_node.name() if active_node is not None else None,
        "layers": [node_info(n, doc, active_node) for n in nodes],
    }


def show_document(doc):
    """Best-effort: attach `doc` to a view in the active window and activate it.

    A created document with no view is garbage-collected once the Python
    wrapper is dropped (it vanishes from instance.documents() between
    calls), so adding a view is what keeps it alive and visible.
    """
    try:
        window = Krita.instance().activeWindow()
        if window is not None:
            views = doc.views() if hasattr(doc, "views") else []
            if not views:
                window.addView(doc)
    except Exception:
        pass
    try:
        Krita.instance().setActiveDocument(doc)
    except Exception:
        pass


def _serializable(value):
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, (list, tuple)):
        return [_serializable(v) for v in value]
    if isinstance(value, dict):
        return {str(k): _serializable(v) for k, v in value.items()}
    return str(value)


# --- pixel painting helpers (paint layers, document coordinates) -----------

def _parse_hex(color_hex):
    s = color_hex.lstrip("#")
    if len(s) == 6:
        s += "ff"
    if len(s) != 8:
        raise ValueError(f"Invalid colour {color_hex!r}; expected #RRGGBB[AA]")
    r, g, b, a = (int(s[i:i + 2], 16) for i in (0, 2, 4, 6))
    return bytes((b, g, r, a))  # Krita pixelData byte order is BGRA


def _require_paint(node):
    if node.type() != "paintlayer":
        raise RuntimeError(f"Node {node.name()!r} is a {node.type()}, not a paint layer; painting needs a paintlayer")


def _load_pixels(doc, node):
    _require_paint(node)
    w, h = int(doc.width()), int(doc.height())
    ba = bytearray(node.pixelData(0, 0, w, h).data())
    if len(ba) < w * h * 4:
        ba.extend(b"\x00" * (w * h * 4 - len(ba)))
    return ba, w, h


def _store_pixels(doc, node, ba, w, h):
    # No full refreshProjection() here: it forces a complete document
    # re-render per painting call, making multi-op scenes quadratic.
    # node.update() marks just this node's tiles dirty for the next
    # projection; export/analyse refresh explicitly before reading.
    node.setPixelData(QByteArray(bytes(ba)), 0, 0, w, h)
    _safe(lambda: node.update())


def _hash01(x, y):
    v = math.sin(x * 12.9898 + y * 78.233) * 43758.5453
    return v - math.floor(v)


def _brush_alpha(kind, dx, dy, radius, ax, ay, cx, cy):
    d = math.hypot(dx, dy) / radius if radius > 0 else 0.0
    if d > 1.0:
        return 0.0
    if kind == "flat":
        return 1.0
    if kind == "chalk":
        return (1.0 - d * 0.35) * (0.45 + 0.55 * _hash01(ax, ay))
    if kind == "splatter":
        density = (1.0 - d) * 1.5
        return 1.0 if _hash01(ax + int(cx) * 3, ay + int(cy) * 5) < density else 0.0
    # "round": soft-edged dab
    return max(0.0, 1.0 - d) ** 0.7


def _stamp(ba, w, h, cx, cy, radius, px, brush="round", opacity=1.0, erase=False):
    x0, x1 = max(0, int(cx - radius)), min(w - 1, int(cx + radius))
    y0, y1 = max(0, int(cy - radius)), min(h - 1, int(cy + radius))
    src_a_scale = opacity * (px[3] / 255.0)
    for y in range(y0, y1 + 1):
        base = y * w * 4
        for x in range(x0, x1 + 1):
            sa = _brush_alpha(brush, x - cx, y - cy, radius, x, y, cx, cy) * src_a_scale
            if sa <= 0:
                continue
            off = base + x * 4
            if erase:
                ba[off + 3] = int(ba[off + 3] * (1.0 - sa))
            elif sa >= 0.999:
                ba[off:off + 4] = px
            else:
                for i in range(3):
                    ba[off + i] = int(px[i] * sa + ba[off + i] * (1.0 - sa))
                ba[off + 3] = int(255 * sa + ba[off + 3] * (1.0 - sa))


BRUSH_PATTERNS = ("round", "flat", "chalk", "splatter")


def paint_polyline(doc, node, pts, color_hex, size=5.0, brush="round", opacity=1.0, erase=False):
    """Paint a polyline with a simulated brush dab.

    brush: "round" (soft-edged), "flat" (hard disc), "chalk" (grainy),
    or "splatter" (speckled). opacity scales dab alpha (0..1).
    erase=True replaces dab colour with destination-out alpha erasure.
    """
    if brush not in BRUSH_PATTERNS:
        raise ValueError(f"brush must be one of {BRUSH_PATTERNS}, got {brush!r}")
    ba, w, h = _load_pixels(doc, node)
    px = _parse_hex(color_hex)
    radius = max(0.5, float(size) / 2.0)
    step = max(1.0, radius / 1.5)
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        dist = math.hypot(x2 - x1, y2 - y1)
        n = max(1, int(dist / step))
        for i in range(n + 1):
            t = i / n
            _stamp(ba, w, h, x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, radius, px, brush, float(opacity), erase)
    if len(pts) == 1:
        _stamp(ba, w, h, pts[0][0], pts[0][1], radius, px, brush, float(opacity), erase)
    _store_pixels(doc, node, ba, w, h)


def erase_polyline(doc, node, pts, size=20.0, opacity=1.0):
    """Erase along a polyline by reducing pixel alpha (destination-out)."""
    paint_polyline(doc, node, pts, "#000000", size=size, brush="round",
                   opacity=opacity, erase=True)


def paint_native_line(doc, node, p1, p2, color_hex, pressure=1.0):
    """Paint one segment with Krita's native brush engine.

    Uses the active view's current paintop preset + brush size, with the
    foreground colour set from `color_hex` (ManagedColor). Segment only;
    callers loop over their polyline. Refresh the projection afterwards
    (exec_python does this automatically) before reading pixels back.
    """
    from krita import ManagedColor

    view = Krita.instance().activeWindow().activeView()
    if view is None:
        raise RuntimeError("No active Krita view for native painting (open a document window first)")
    view.setForeGroundColor(ManagedColor.fromQColor(QColor(color_hex), view.canvas()))
    node.paintLine(
        QPoint(int(p1[0]), int(p1[1])), QPoint(int(p2[0]), int(p2[1])),
        float(pressure), float(pressure), "",
    )


def fill_rect(doc, node, x, y, w, h, color_hex):
    ba, doc_w, doc_h = _load_pixels(doc, node)
    px = _parse_hex(color_hex)
    x0, y0 = max(0, int(x)), max(0, int(y))
    x1, y1 = min(doc_w, int(x) + int(w)), min(doc_h, int(y) + int(h))
    row = px * max(0, x1 - x0)
    for yy in range(y0, y1):
        off = (yy * doc_w + x0) * 4
        ba[off:off + len(row)] = row
    _store_pixels(doc, node, ba, doc_w, doc_h)


def fill_layer(doc, node, color_hex):
    ba, w, h = _load_pixels(doc, node)
    px = _parse_hex(color_hex)
    ba[:] = px * (w * h)
    _store_pixels(doc, node, ba, w, h)


def fill_ellipse(doc, node, x, y, w, h, color_hex):
    ba, doc_w, doc_h = _load_pixels(doc, node)
    px = _parse_hex(color_hex)
    for row in range(int(h)):
        dy = (row + 0.5) / h * 2.0 - 1.0
        half = math.sqrt(max(0.0, 1.0 - dy * dy)) * w / 2.0
        x0 = max(0, int(round(x + w / 2.0 - half)))
        x1 = min(doc_w, int(round(x + w / 2.0 + half)))
        yy = int(y) + row
        if 0 <= yy < doc_h and x1 > x0:
            off = (yy * doc_w + x0) * 4
            ba[off:off + (x1 - x0) * 4] = px * (x1 - x0)
    _store_pixels(doc, node, ba, doc_w, doc_h)


def fill_polygon(doc, node, pts, color_hex):
    ba, doc_w, doc_h = _load_pixels(doc, node)
    px = _parse_hex(color_hex)
    ymin = max(0, int(math.ceil(min(p[1] for p in pts))))
    ymax = min(doc_h, int(math.floor(max(p[1] for p in pts))))
    n = len(pts)
    for yy in range(ymin, ymax):
        yc = yy + 0.5
        xs = []
        for i in range(n):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % n]
            if (y1 <= yc < y2) or (y2 <= yc < y1):
                xs.append(x1 + (yc - y1) * (x2 - x1) / (y2 - y1))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            x0 = max(0, int(round(xs[i])))
            x1 = min(doc_w, int(round(xs[i + 1])))
            if x1 > x0:
                off = (yy * doc_w + x0) * 4
                ba[off:off + (x1 - x0) * 4] = px * (x1 - x0)
    _store_pixels(doc, node, ba, doc_w, doc_h)


def flip_document(doc, horizontal=True):
    """Flip every paint layer's pixels in place (vector/text nodes untouched)."""
    w, h = int(doc.width()), int(doc.height())
    for node in _walk_nodes(doc.rootNode()):
        if node.type() != "paintlayer":
            continue
        ba, _, _ = _load_pixels(doc, node)
        flipped = bytearray(len(ba))
        if horizontal:
            for yy in range(h):
                base = yy * w * 4
                for xx in range(w):
                    src = base + xx * 4
                    dst = base + (w - 1 - xx) * 4
                    flipped[dst:dst + 4] = ba[src:src + 4]
        else:
            rowlen = w * 4
            for yy in range(h):
                flipped[yy * rowlen:(yy + 1) * rowlen] = ba[(h - 1 - yy) * rowlen:(h - yy) * rowlen]
        _store_pixels(doc, node, flipped, w, h)


# --- export / analyse --------------------------------------------------------

def _qimage_from_projection(doc, x, y, w, h):
    _safe(lambda: doc.refreshProjection())
    data = doc.rootNode().projectionPixelData(int(x), int(y), int(w), int(h)).data()
    img = QImage(data, int(w), int(h), QImage.Format.Format_ARGB32)
    img._keepalive_data = data  # QImage may share the bytes; keep them alive
    return img


def _save_qimage(img, out_path):
    out_dir = os.path.dirname(os.path.abspath(out_path))
    os.makedirs(out_dir, exist_ok=True)
    target = img
    if os.path.splitext(out_path)[1].lower() in (".jpg", ".jpeg") and img.hasAlphaChannel():
        canvas = QImage(img.size(), QImage.Format.Format_ARGB32)
        canvas.fill(QColor(255, 255, 255))
        painter = QPainter(canvas)
        painter.drawImage(0, 0, img)
        painter.end()
        target = canvas
    if not target.save(out_path):
        raise RuntimeError(f"QImage.save failed for {out_path}")


def _export_preview(payload):
    doc = get_document(payload.get("document"))
    region = payload.get("region")
    if region:
        x, y = int(region["x"]), int(region["y"])
        w, h = int(region["width"]), int(region["height"])
    else:
        x, y, w, h = 0, 0, int(doc.width()), int(doc.height())
    img = _qimage_from_projection(doc, x, y, w, h)
    max_dim = payload.get("max_dimension")
    if max_dim and max(w, h) > int(max_dim):
        scale = int(max_dim) / max(w, h)
        nw, nh = max(1, int(w * scale)), max(1, int(h * scale))
        img = img.scaled(nw, nh, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
        w, h = nw, nh
    out_path = os.path.join(tempfile.gettempdir(), f"krita_mcp_preview_{os.getpid()}_{abs(hash(doc.name())) % 99999}.png")
    _save_qimage(img, out_path)
    resp = {"status": "ok", "path": out_path, "width": w, "height": h,
            "document": doc.name(), "image_id": doc.name(),
            "size_bytes": os.path.getsize(out_path)}
    if region:
        resp["region"] = region
    return resp


def _export_image(payload):
    out_path = payload.get("path") or ""
    if not out_path:
        return {"status": "error", "error": "export_image requires 'path'"}
    doc = get_document(payload.get("document"))
    ext = os.path.splitext(out_path)[1].lower()
    if ext == ".kra":
        saved = _safe(lambda: doc.saveAs(out_path))
        if not saved:
            raise RuntimeError(f"saveAs failed for {out_path}")
    elif ext in (".png", ".jpg", ".jpeg"):
        img = _qimage_from_projection(doc, 0, 0, doc.width(), doc.height())
        _save_qimage(img, out_path)
    else:
        raise RuntimeError(f"Unsupported export extension {ext!r}; use .png/.jpg/.jpeg (flattened) or .kra (native)")
    return {"status": "ok", "path": out_path, "document": doc.name(),
            "image_id": doc.name(), "size_bytes": os.path.getsize(out_path)}


def _export_layer(payload):
    out_path = payload.get("path") or ""
    if not out_path:
        return {"status": "error", "error": "export_layer requires 'path'"}
    doc = get_document(payload.get("document"))
    node = get_layer(doc, payload.get("layer"))
    w, h = int(doc.width()), int(doc.height())
    data = node.pixelData(0, 0, w, h).data() if node.type() == "paintlayer" else None
    if data is None:
        # Non-paint nodes: fall back to their projection.
        data = node.projectionPixelData(0, 0, w, h).data()
    img = QImage(data, w, h, QImage.Format.Format_ARGB32)
    img._keepalive_data = data
    _save_qimage(img, out_path)
    return {"status": "ok", "path": out_path, "document": doc.name(),
            "image_id": doc.name(), "layer_id": node.name(), "layer_name": node.name(),
            "width": w, "height": h, "size_bytes": os.path.getsize(out_path)}


def _composite_samples(doc, points):
    """Sample BGRA tuples at points from the flattened projection (one fetch when small)."""
    _safe(lambda: doc.refreshProjection())
    w, h = int(doc.width()), int(doc.height())
    if w * h <= 4_000_000:
        data = doc.rootNode().projectionPixelData(0, 0, w, h).data()
        out = []
        for (x, y) in points:
            off = (int(y) * w + int(x)) * 4
            out.append(tuple(data[off:off + 4]))
        return out
    out = []
    for (x, y) in points:
        d = doc.rootNode().projectionPixelData(int(x), int(y), 1, 1).data()
        out.append(tuple(d[:4]))
    return out


def _analyse_image(payload):
    doc = get_document(payload.get("document"))
    grid = max(1, min(64, int(payload.get("grid") or 16)))
    w, h = int(doc.width()), int(doc.height())
    points = []
    coords = []
    for gy in range(grid):
        for gx in range(grid):
            x = min(w - 1, int((gx + 0.5) * w / grid))
            y = min(h - 1, int((gy + 0.5) * h / grid))
            points.append((x, y))
            coords.append((gx, gy))
    samples = _composite_samples(doc, points)
    sum_r = sum_g = sum_b = lum_sum = 0.0
    lum_min, lum_max = 1.0, 0.0
    buckets = {}
    rows = []
    row = []
    for (gx, gy), (b, g, r, _a) in zip(coords, samples):
        rn, gn, bn = r / 255.0, g / 255.0, b / 255.0
        sum_r += rn
        sum_g += gn
        sum_b += bn
        lum = 0.2126 * rn + 0.7152 * gn + 0.0722 * bn
        lum_sum += lum
        lum_min = min(lum_min, lum)
        lum_max = max(lum_max, lum)
        key = (round(rn * 15), round(gn * 15), round(bn * 15))
        bk = buckets.setdefault(key, [0, 0.0, 0.0, 0.0])
        bk[0] += 1
        bk[1] += rn
        bk[2] += gn
        bk[3] += bn
        if grid <= 16:
            row.append("#%02x%02x%02x" % (r, g, b))
            if gx == grid - 1:
                rows.append(row)
                row = []
    count = grid * grid
    dom = max(buckets.values(), key=lambda bk: bk[0])
    return {"status": "ok", "result": {
        "image": document_info(doc),
        "active_document": doc.name(),
        "selection": None,  # Krita selection introspection is not exposed to plug-ins yet
        "average_color": "#%02x%02x%02x" % tuple(int(round(v / count * 255)) for v in (sum_r, sum_g, sum_b)),
        "dominant_color": "#%02x%02x%02x" % tuple(int(round(v / dom[0] * 255)) for v in dom[1:]),
        "luminance": {"min": round(lum_min, 4), "mean": round(lum_sum / count, 4), "max": round(lum_max, 4)},
        "samples": count,
        "sample_grid": rows if grid <= 16 else None,
    }}


def _sample_pixel(payload):
    doc = get_document(payload.get("document"))
    x, y = int(payload.get("x")), int(payload.get("y"))
    if not (0 <= x < doc.width() and 0 <= y < doc.height()):
        raise ValueError(f"pixel ({x}, {y}) outside image {doc.width()}x{doc.height()}")
    (b, g, r, a) = _composite_samples(doc, [(x, y)])[0]
    return {"status": "ok", "result": {
        "x": x, "y": y, "hex": "#%02x%02x%02x" % (r, g, b),
        "rgba_linear": [round(v / 255.0, 4) for v in (r, g, b, a)],
    }}


def _list_brush_presets(payload):
    inst = Krita.instance()
    names = []
    try:
        res = inst.resources("preset")
        if isinstance(res, dict):
            names = sorted(res.keys())
    except Exception:
        names = []
    current = None
    try:
        view = inst.activeWindow().activeView()
        preset = view.currentBrushPreset() if view else None
        current = preset.name() if preset is not None else None
    except Exception:
        current = None
    return {"status": "ok", "result": {"presets": names, "count": len(names), "current": current}}


def _set_brush_preset(payload):
    name = payload.get("name") or ""
    inst = Krita.instance()
    try:
        res = inst.resources("preset") or {}
    except Exception:
        res = {}
    if not isinstance(res, dict) or name not in res:
        return {"status": "error",
                "error": f"Unknown brush preset {name!r}; call krita_list_brush_presets for valid names"}
    window = inst.activeWindow()
    view = window.activeView() if window else None
    if view is None:
        return {"status": "error", "error": "No active Krita view to set the brush preset on"}
    view.setCurrentBrushPreset(res[name])
    current = None
    try:
        current = view.currentBrushPreset().name()
    except Exception:
        current = None
    return {"status": "ok", "result": {"current": current, "requested": name}}


def _animated_nodes(doc):
    return [n for n in _walk_nodes(doc.rootNode()) if _safe(lambda: n.animated(), False)]


def _import_animation_frames(payload):
    doc = get_document(payload.get("document"))
    paths = payload.get("paths") or []
    if not paths:
        return {"status": "error", "error": "import_animation_frames requires 'paths'"}
    ok = doc.importAnimation(
        list(paths), int(payload.get("first_frame", 0)), int(payload.get("step", 1))
    )
    if not ok:
        raise RuntimeError(f"importAnimation failed for {len(paths)} files")
    nodes = _animated_nodes(doc)
    node = nodes[0] if nodes else _safe(lambda: doc.activeNode())
    start, end = int(doc.playBackStartTime()), int(doc.playBackEndTime())
    frames = [t for t in range(start, end + 1) if node is not None and node.hasKeyframeAtTime(t)]
    return {"status": "ok", "result": {
        "document": doc.name(), "image_id": doc.name(),
        "animated_layer": node.name() if node is not None else None,
        "keyframe_times": frames, "fps": doc.framesPerSecond(),
        "playback": [start, end],
    }}


def _export_animation_frames(payload):
    doc = get_document(payload.get("document"))
    out_dir = payload.get("output_dir") or ""
    if not out_dir:
        return {"status": "error", "error": "export_animation_frames requires 'output_dir'"}
    os.makedirs(out_dir, exist_ok=True)
    first = int(payload.get("first_frame") or 0)
    last_arg = payload.get("last_frame")
    if last_arg is not None:
        last = int(last_arg)
    else:
        # Playback end can be in centiseconds after importAnimation;
        # default to the last actual keyframe time instead.
        start_t = int(doc.playBackStartTime())
        end_t = int(doc.playBackEndTime())
        key_times = [
            t for n in _animated_nodes(doc)
            for t in range(start_t, end_t + 1) if n.hasKeyframeAtTime(t)
        ]
        last = max(key_times) if key_times else end_t
    current = _safe(lambda: doc.currentTime(), first)
    paths = []
    try:
        for t in range(first, last + 1):
            doc.setCurrentTime(t)
            doc.refreshProjection()
            img = _qimage_from_projection(doc, 0, 0, doc.width(), doc.height())
            p = os.path.join(out_dir, f"frame_{t:04d}.png")
            _save_qimage(img, p)
            paths.append(p)
    finally:
        _safe(lambda: doc.setCurrentTime(current))
    return {"status": "ok", "result": {
        "document": doc.name(), "image_id": doc.name(),
        "output_dir": out_dir, "frames": paths, "count": len(paths),
        "fps": doc.framesPerSecond(), "first_frame": first, "last_frame": last,
    }}


# --- command dispatch --------------------------------------------------------

def _execute_command(payload):
    if not isinstance(payload, dict):
        return {"status": "error", "error": "Payload must be a JSON object"}
    cmd_type = payload.get("type")

    if cmd_type == "ping":
        docs = _documents()
        active = _safe(lambda: Krita.instance().activeDocument())
        return {"status": "ok", "version": BRIDGE_VERSION, "protocol": PROTOCOL,
                "backend": "krita", "images_open": len(docs),
                "documents_open": len(docs),
                "active_document": active.name() if active is not None else None,
                "active_image_id": active.name() if active is not None else None}

    if cmd_type == "exec_python":
        code = payload.get("code") or ""
        if not code.strip():
            return {"status": "error", "error": "Empty code"}
        ns = {
            "Krita": Krita,
            "QColor": QColor,
            "QImage": QImage,
            "QByteArray": QByteArray,
            "QPoint": QPoint,
            "QPointF": QPointF,
            "QRectF": QRectF,
            "QPainterPath": QPainterPath,
            "Qt": Qt,
            "math": math,
            "json": json,
            "result": None,
            "get_document": get_document,
            "get_layer": get_layer,
            "document_info": document_info,
            "node_info": node_info,
            "show_document": show_document,
            "fill_rect": fill_rect,
            "fill_ellipse": fill_ellipse,
            "fill_polygon": fill_polygon,
            "fill_layer": fill_layer,
            "paint_polyline": paint_polyline,
            "erase_polyline": erase_polyline,
            "paint_native_line": paint_native_line,
            "flip_document": flip_document,
        }
        captured = io.StringIO()
        with contextlib.redirect_stdout(captured):
            exec(compile(code, "<krita-mcp>", "exec"), ns)
        # Native paint ops land asynchronously; refresh so later
        # export/analyse/sample reads in this session see them.
        _safe(lambda: Krita.instance().activeDocument().refreshProjection())
        resp = {"status": "ok", "result": _serializable(ns.get("result"))}
        out = captured.getvalue().strip()
        if out:
            resp["stdout"] = out
        return resp

    if cmd_type == "list_images":
        document = payload.get("document", payload.get("image_id"))
        if document is None:
            return {"status": "ok", "result": [document_info(d) for d in _documents()]}
        return {"status": "ok", "result": document_info(get_document(document))}

    if cmd_type == "open_image":
        path = payload.get("path") or ""
        if not path:
            return {"status": "error", "error": "open_image requires 'path'"}
        doc = Krita.instance().openDocument(path)
        if doc is None:
            raise RuntimeError(f"Krita could not open {path!r}")
        show_document(doc)
        return {"status": "ok", "result": document_info(doc)}

    if cmd_type == "export_preview":
        return _export_preview(payload)

    if cmd_type == "export_image":
        return _export_image(payload)

    if cmd_type == "export_layer":
        return _export_layer(payload)

    if cmd_type == "analyse_image":
        return _analyse_image(payload)

    if cmd_type == "sample_pixel":
        return _sample_pixel(payload)

    if cmd_type == "list_brush_presets":
        return _list_brush_presets(payload)

    if cmd_type == "set_brush_preset":
        return _set_brush_preset(payload)

    if cmd_type == "import_animation_frames":
        return _import_animation_frames(payload)

    if cmd_type == "export_animation_frames":
        return _export_animation_frames(payload)

    return {"status": "error", "error": f"Unknown command: {cmd_type}"}


def _handle_frame(body):
    try:
        return _execute_command(json.loads(body.decode("utf-8")))
    except Exception:
        return {"status": "error", "error": traceback.format_exc()}


# --- socket server (worker threads -> main-thread execution via signal) -----

class _Handler(socketserver.BaseRequestHandler):
    extension = None  # set by the extension before serving

    def handle(self):
        self.request.settimeout(180)
        f = self.request.makefile("rb")
        try:
            header = f.read(_HEADER.size)
            if len(header) < _HEADER.size:
                return
            (length,) = _HEADER.unpack(header)
            if length > MAX_PAYLOAD:
                resp = {"status": "error", "error": f"Payload too large: {length} bytes"}
                body = json.dumps(resp).encode("utf-8")
                self.request.sendall(_HEADER.pack(len(body)) + body)
                return
            body = b""
            while len(body) < length:
                chunk = f.read(min(65536, length - len(body)))
                if not chunk:
                    return
                body += chunk
            framed = self.extension.submit(body)
            self.request.sendall(framed)
        except (OSError, ConnectionError):
            log.warning("client handling failed", exc_info=True)
        finally:
            try:
                f.close()
            except Exception:
                pass


class KritaMcpExtension(Extension):
    execute_requested = pyqtSignal(int, bytes)

    def __init__(self, parent):
        super().__init__(parent)
        self._pending = {}
        self._pending_lock = threading.Lock()
        self._next_id = 0
        self._server = None
        self.execute_requested.connect(self._on_execute)

    # Extension lifecycle: setup() runs when Krita loads the plug-in.
    def setup(self):
        self.start_server()

    def createActions(self, window):
        try:
            action = window.createAction("krita_mcp_start_server", "Start MCP Socket Server")
            action.triggered.connect(self.start_server)
        except Exception:
            log.warning("could not register MCP action", exc_info=True)

    def start_server(self):
        if self._server is not None:
            log.info("Krita MCP bridge already running on %s:%s", HOST, PORT)
            return
        handler = type("BoundHandler", (_Handler,), {"extension": self})

        class _Server(socketserver.ThreadingTCPServer):
            allow_reuse_address = True  # survive quick restarts (TIME_WAIT)

        try:
            server = _Server((HOST, PORT), handler)
        except OSError as e:
            # Another Krita instance may hold the port right now (its bridge
            # will serve us); retry periodically instead of giving up forever.
            log.error("Cannot bind %s:%s: %s (retrying in 5s)", HOST, PORT, e)
            QTimer.singleShot(5000, self.start_server)
            return
        server.daemon_threads = True
        self._server = server
        thread = threading.Thread(target=server.serve_forever, name="krita-mcp-bridge", daemon=True)
        thread.start()
        log.info("Krita MCP bridge v%s listening on %s:%s", BRIDGE_VERSION, HOST, PORT)

    def stop_server(self):
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None

    def submit(self, body):
        with self._pending_lock:
            self._next_id += 1
            req_id = self._next_id
            event = threading.Event()
            holder = {}
            self._pending[req_id] = (event, holder)
        self.execute_requested.emit(req_id, body)
        if not event.wait(timeout=180):
            with self._pending_lock:
                self._pending.pop(req_id, None)
            resp = {"status": "error", "error": "Krita main thread did not respond within 180s"}
            body_out = json.dumps(resp).encode("utf-8")
            return _HEADER.pack(len(body_out)) + body_out
        return holder["framed"]

    def _on_execute(self, req_id, body):
        # Runs on Krita's main thread (queued signal connection).
        try:
            resp = _handle_frame(body)
        except Exception:
            resp = {"status": "error", "error": traceback.format_exc()}
        body_out = json.dumps(resp).encode("utf-8")
        framed = _HEADER.pack(len(body_out)) + body_out
        with self._pending_lock:
            entry = self._pending.pop(req_id, None)
        if entry is not None:
            entry[1]["framed"] = framed
            entry[0].set()
