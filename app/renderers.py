"""Renderers: procedural scenes and base-image finishing in GIMP/Krita.

Each renderer takes a `step(name, fn)` callback (provided by jobs.py)
that times and records every sub-step. All GIMP/Krita work goes through
the unified KritaGIMP MCP server module (kritagimp_mcp.server) in-process.
"""
import io
import json
import os

import kritagimp_mcp.server as srv
from app.scenes import gimp_code, krita_code, prims_for

W, H = 800, 600


def _j(s):
    d = json.loads(s)
    assert d.get("status") == "ok", d
    return d.get("result", d)


def _resize_cover_to(png_bytes, out_path, size=(W, H)):
    from PIL import Image

    im = Image.open(io.BytesIO(png_bytes)).convert("RGB")
    target_ratio = size[0] / size[1]
    ratio = im.width / im.height
    if ratio > target_ratio:
        new_w = int(im.height * target_ratio)
        x0 = (im.width - new_w) // 2
        im = im.crop((x0, 0, x0 + new_w, im.height))
    else:
        new_h = int(im.width / target_ratio)
        y0 = (im.height - new_h) // 2
        im = im.crop((0, y0, im.width, y0 + new_h))
    im = im.resize(size)
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    im.save(out_path, "PNG")


def save_generated(png_bytes, out_path):
    _resize_cover_to(png_bytes, out_path)


def render_gimp_procedural(spec, out_path, step):
    prims = prims_for(spec)
    created = step("create_canvas", lambda: _j(srv.create_canvas(W, H, spec.get("bg", "#ffffff"), name="AppScene")))
    img = created["image_id"]
    try:
        step("paint_scene", lambda: _j(srv.run_gimp_python(gimp_code(img, prims))))
        step("save_image", lambda: _j(srv.save_image(path=out_path, image_id=img)))
    finally:
        step("close_image", lambda: srv.close_image(image_id=img))


def render_krita_procedural(spec, out_path, step):
    prims = prims_for(spec)
    res = step("create_and_paint", lambda: _j(srv.run_krita_python(krita_code(spec["slug"], prims))))
    doc_name = res["document"]
    try:
        step("save_image", lambda: _j(srv.krita_save_image(path=out_path, document=doc_name)))
    finally:
        step("close_image", lambda: srv.krita_close_image(document=doc_name))


def finish_gimp(base_path, out_path, caption, frame, step):
    """Open a base image in GIMP, enhance a duplicate layer, frame/caption, export."""
    opened = step("open_in_gimp", lambda: _j(srv.open_image(base_path)))
    img = opened["image_id"]
    width, height = opened["width"], opened["height"]
    try:
        base_layer = opened["layers"][0]["layer_id"]
        dup = step("duplicate_layer", lambda: _j(srv.duplicate_layer(image_id=img, layer_id=base_layer)))
        step("rename_enhanced", lambda: _j(srv.set_layer_properties(
            image_id=img, layer_id=dup["layer_id"], name="Enhanced")))
        step("hide_original", lambda: _j(srv.set_layer_properties(
            image_id=img, layer_id=base_layer, visible=False)))
        step("brightness_contrast", lambda: _j(srv.apply_adjustment(
            image_id=img, layer_id=dup["layer_id"], brightness=0.06, contrast=0.18)))
        sat_code = (
            f"img = get_image({img})\n"
            f"layer = get_layer(img, {dup['layer_id']})\n"
            "ok = layer.hue_saturation(Gimp.HueRange.ALL, 0.0, 0.0, 0.25, 0.0)\n"
            "if not ok:\n"
            "    ok = layer.hue_saturation(Gimp.HueRange.ALL, 0.0, 0.0, 25.0, 0.0)\n"
            "result = {'ok': ok}\n"
        )
        step("saturation", lambda: _j(srv.run_gimp_python(sat_code)))
        if frame:
            step("add_frame", lambda: _j(srv.draw_rectangle_outline(
                x=8, y=8, width=width - 16, height=height - 16,
                color_hex="#ffffff", brush_size=7, image_id=img, layer_name="Frame")))
        if caption:
            txt = step("add_caption", lambda: _j(srv.add_text_layer(
                text=caption, image_id=img, x=40, y=max(10, height - 110),
                size_px=48, color_hex="#ffffff")))
            tx = max(10, (width - int(txt.get("width") or 0)) // 2)
            step("center_caption", lambda: _j(srv.set_layer_properties(
                image_id=img, layer_id=txt["layer_id"], x=tx)))
        step("save_image", lambda: _j(srv.save_image(path=out_path, image_id=img)))
    finally:
        step("close_image", lambda: srv.close_image(image_id=img))


def finish_krita(base_path, out_path, caption, frame, step):
    """Open a base image in Krita, enhance paint layers, frame, export."""
    opened = step("open_in_krita", lambda: _j(srv.krita_open_image(base_path)))
    doc_name = opened["name"]
    width, height = opened["width"], opened["height"]
    try:
        # Brightness/contrast/saturation pass over paint layers (BGRA bytes).
        adjust_code = (
            f"doc = get_document({doc_name!r})\n"
            "def _adjust(node):\n"
            "    if node.type() != 'paintlayer':\n"
            "        return\n"
            "    data = bytearray(node.pixelData(0, 0, doc.width(), doc.height()).data())\n"
            "    for i in range(0, len(data) - 3, 4):\n"
            "        r, g, b = data[i+2], data[i+1], data[i]\n"
            "        lum = 0.299 * r + 0.587 * g + 0.114 * b\n"
            "        for j, c in enumerate((r, g, b)):\n"
            "            v = ((c / 255.0 - 0.5) * 1.15 + 0.5 + 0.05) * 255.0\n"
            "            v = lum + (v - lum) * 1.25\n"
            "            data[i + (2 - j)] = max(0, min(255, int(round(v))))\n"
            "    node.setPixelData(QByteArray(bytes(data)), 0, 0, doc.width(), doc.height())\n"
            "for _li in document_info(doc)['layers']:\n"
            "    if _li['type'] == 'paintlayer':\n"
            "        _adjust(get_layer(doc, _li['name']))\n"
            "doc.refreshProjection()\n"
            "result = {'adjusted': True}\n"
        )
        step("adjust_colours", lambda: _j(srv.run_krita_python(adjust_code)))
        if frame:
            step("add_frame", lambda: _j(srv.krita_draw_line(
                x1=10, y1=10, x2=width - 10, y2=10, color_hex="#ffffff", brush_size=8,
                document=doc_name, new_layer_name="Frame")))
            # remaining three sides as one closed polyline stroke
            step("add_frame_rest", lambda: _j(srv.krita_paint_strokes(
                points=[[width - 10, 10], [width - 10, height - 10], [10, height - 10], [10, 10]],
                color_hex="#ffffff", brush_size=8, document=doc_name,
                layer_name="Frame", engine="native")))
        if caption:
            step("add_caption", lambda: ("skipped: Krita text layers are not exposed yet "
                                         "(caption works in GIMP finish mode)"))
        step("save_image", lambda: _j(srv.krita_save_image(path=out_path, document=doc_name)))
    finally:
        step("close_image", lambda: srv.krita_close_image(document=doc_name))
