"""Tests for gimp_mcp_server against a fake framed bridge socket server."""
import base64
import json
import os
import socket
import struct
import sys
import threading
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import gimp_mcp_server as srv  # noqa: E402

_HEADER = struct.Struct(">I")
PNG_1X1 = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8Xw8AAwMCAO+ip1sAAAAASUVORK5CYII="
)


def _recv_exact(conn, n):
    data = b""
    while len(data) < n:
        chunk = conn.recv(n - len(data))
        if not chunk:
            raise ConnectionError("closed")
        data += chunk
    return data


class FakeBridge(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True)
        self.sock = socket.socket()
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(5)
        self.port = self.sock.getsockname()[1]
        self.last_payload = None
        self.preview_path = "/tmp/gimp_mcp_test_preview.png"
        with open(self.preview_path, "wb") as f:
            f.write(PNG_1X1)

    def run(self):
        while True:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            with conn:
                (length,) = _HEADER.unpack(_recv_exact(conn, 4))
                payload = json.loads(_recv_exact(conn, length))
                self.last_payload = payload
                if payload.get("type") == "ping":
                    resp = {"status": "ok", "version": "2.2", "protocol": 1, "images_open": 1}
                elif payload.get("type") == "export_preview":
                    resp = {"status": "ok", "path": self.preview_path,
                            "size_bytes": len(PNG_1X1), "image_id": 1}
                elif "big-result" in payload.get("code", ""):
                    resp = {"status": "ok", "result": "y" * 200_000}
                else:
                    resp = {"status": "ok", "result": {"echo_code_len": len(payload.get("code", ""))}}
                body = json.dumps(resp).encode()
                framed = _HEADER.pack(len(body)) + body
                # Send in tiny chunks to exercise the client's reassembly.
                for i in range(0, len(framed), 7):
                    conn.sendall(framed[i:i + 7])


class TestServer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bridge = FakeBridge()
        cls.bridge.start()
        srv.GIMP_PORT = cls.bridge.port
        # Isolate autostart pidfiles from any real autostarted apps.
        srv._AUTOSTART_PIDFILE = "/tmp/gimp_mcp_test_pidfile.json"
        srv._KRITA_PIDFILE = "/tmp/krita_mcp_test_pidfile.json"
        for pidfile in (srv._AUTOSTART_PIDFILE, srv._KRITA_PIDFILE):
            try:
                os.remove(pidfile)
            except OSError:
                pass

    def test_ping(self):
        res = json.loads(srv.gimp_ping())
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["version"], "2.2")

    def test_large_request_and_response(self):
        res = srv.send_to_gimp({"type": "exec_python", "code": "big-result " + "x" * 200_000})
        self.assertEqual(len(res["result"]), 200_000)
        self.assertEqual(len(self.bridge.last_payload["code"]), 200_011)

    def test_create_canvas_sends_validated_code(self):
        res = json.loads(srv.create_canvas(320, 200, "#AbC123", name="T"))
        self.assertEqual(res["status"], "ok")
        code = self.bridge.last_payload["code"]
        self.assertIn("Gimp.Image.new(320, 200", code)
        self.assertIn("'#abc123'", code)
        self.assertIn("'T'", code)

    def test_none_defaults_emit_python_none_not_null(self):
        srv.add_layer()
        code = self.bridge.last_payload["code"]
        self.assertIn("get_image(None)", code)
        self.assertNotIn("null", code)
        srv.draw_line(0, 0, 10, 10)
        code = self.bridge.last_payload["code"]
        self.assertNotIn("null", code)
        srv.set_layer_properties(1, 2, visible=True)
        code = self.bridge.last_payload["code"]
        self.assertIn("True", code)
        self.assertNotIn("true", code)

    def test_fill_ellipse_code_overlaps_strokes(self):
        # 1px scanline strokes render translucent; template must overlap.
        srv.fill_ellipse(x=0, y=0, width=50, height=40)
        code = self.bridge.last_payload["code"]
        self.assertIn("context_set_opacity(100.0)", code)
        self.assertIn("context_set_brush_size(3.0)", code)

    def test_analyse_and_sample_payloads(self):
        srv.analyse_image(grid=8)
        self.assertEqual(self.bridge.last_payload["type"], "analyse_image")
        self.assertEqual(self.bridge.last_payload["grid"], 8)
        srv.sample_pixel(5, 6, image_id=3)
        self.assertEqual(self.bridge.last_payload["type"], "sample_pixel")
        self.assertEqual((self.bridge.last_payload["x"], self.bridge.last_payload["y"]), (5, 6))
        self.assertEqual(self.bridge.last_payload["image_id"], 3)
        with self.assertRaises(ValueError):
            srv.analyse_image(grid=0)

    def test_inspect_region_payload(self):
        content = srv.inspect_region(10, 20, 100, 80, image_id=2)
        self.assertEqual(content[0].type, "image")
        region = self.bridge.last_payload["region"]
        self.assertEqual(region, {"x": 10, "y": 20, "width": 100, "height": 80})

    def test_layer_mode_and_adjustment_validation(self):
        srv.set_layer_properties(1, 2, mode="multiply")
        self.assertIn("MULTIPLY", self.bridge.last_payload["code"])
        with self.assertRaises(ValueError):
            srv.set_layer_properties(1, 2, mode="bogus")
        with self.assertRaises(ValueError):
            srv.apply_adjustment()
        with self.assertRaises(ValueError):
            srv.apply_adjustment(brightness=500)
        srv.apply_adjustment(desaturate="luma")
        self.assertIn("getattr(Gimp.DesaturateMode, 'LUMA')", self.bridge.last_payload["code"])

    def test_krita_ping_and_payloads(self):
        old_port, old_auto = srv.KRITA_PORT, srv.KRITA_AUTOSTART
        srv.KRITA_PORT, srv.KRITA_AUTOSTART = srv.GIMP_PORT, False
        try:
            res = json.loads(srv.krita_ping())
            self.assertEqual(res["status"], "ok")
            srv.krita_create_canvas(320, 240, "#AABBCC", "T")
            code = self.bridge.last_payload["code"]
            self.assertIn("createDocument", code)
            self.assertIn("'#aabbcc'", code)
            srv.krita_list_images("doc1")
            self.assertEqual(self.bridge.last_payload["type"], "list_images")
            self.assertEqual(self.bridge.last_payload["document"], "doc1")
            srv.krita_fill_rectangle(1, 2, 30, 40, "#ff0000")
            self.assertIn("fill_rect", self.bridge.last_payload["code"])
        finally:
            srv.KRITA_PORT, srv.KRITA_AUTOSTART = old_port, old_auto

    def test_krita_validation(self):
        with self.assertRaises(ValueError):
            srv.krita_create_canvas(320, 240, background_hex="red")
        with self.assertRaises(ValueError):
            srv.krita_flip_image(orientation="diagonal")
        with self.assertRaises(ValueError):
            srv.krita_save_image("/tmp/x.xcf")

    def test_krita_autostart_fake_launcher(self):
        port = self._dead_port()
        listener = socket.socket()
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)

        class DummyProc:
            def poll(self):
                return None

        def fake_launch():
            listener.bind(("127.0.0.1", port))
            listener.listen(5)

            def serve():
                while True:
                    try:
                        conn, _ = listener.accept()
                    except OSError:
                        return
                    try:
                        with conn:
                            (n,) = _HEADER.unpack(_recv_exact(conn, 4))
                            _recv_exact(conn, n)
                            body = json.dumps({"status": "ok", "version": "fake-krita"}).encode()
                            conn.sendall(_HEADER.pack(len(body)) + body)
                    except (ConnectionError, OSError, struct.error):
                        continue

            threading.Thread(target=serve, daemon=True).start()
            return DummyProc()

        old = (srv.KRITA_PORT, srv.KRITA_AUTOSTART, srv._launch_krita, srv._krita_autostart_proc)
        srv.KRITA_PORT, srv.KRITA_AUTOSTART = port, True
        srv._launch_krita, srv._krita_autostart_proc = fake_launch, None
        try:
            res = json.loads(srv.krita_ping())
        finally:
            srv.KRITA_PORT, srv.KRITA_AUTOSTART, srv._launch_krita, srv._krita_autostart_proc = old
            listener.close()
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["version"], "fake-krita")

    def test_mode_normalization_and_backends_status(self):
        self.assertEqual(srv._normalize_mode("console"), "headless")
        self.assertEqual(srv._normalize_mode("display"), "gui")
        self.assertEqual(srv._normalize_mode("bogus"), "headless")
        self.assertEqual(srv._normalize_mode(None), "headless")
        self.assertEqual(srv._normalize_render_mode("pixel"), "raster")
        self.assertEqual(srv._normalize_render_mode("flat"), "vector")
        self.assertEqual(srv._normalize_render_mode(None), "raster")
        self.assertEqual(srv._normalize_render_mode("bogus"), "raster")
        old = (srv.GIMP_PORT, srv.KRITA_PORT)
        srv.GIMP_PORT = srv.KRITA_PORT = self._dead_port()
        try:
            res = json.loads(srv.backends_status())
        finally:
            srv.GIMP_PORT, srv.KRITA_PORT = old
        self.assertEqual(res["status"], "ok")
        for backend in ("gimp", "krita"):
            b = res["backends"][backend]
            self.assertFalse(b["port_open"])
            self.assertIn(b["configured_mode"], ("auto", "gui", "headless"))
            self.assertIn(b["effective_mode"], ("gui", "headless"))
            self.assertIn(b["render_mode_default"], ("raster", "vector"))

    def test_launch_gimp_headless_args(self):
        captured = {}

        class DummyProc:
            def poll(self):
                return None

        def fake_launch_app(*args, **kwargs):
            captured["args"] = args
            captured["kwargs"] = kwargs
            return DummyProc()

        old = (srv.GIMP_MODE, srv._launch_app)
        srv.GIMP_MODE, srv._launch_app = "headless", fake_launch_app
        try:
            srv._launch_gimp()
        finally:
            srv.GIMP_MODE, srv._launch_app = old
        self.assertIn("-i", captured["args"][1])
        self.assertEqual(captured["kwargs"].get("display_mode"), "headless")
        self.assertFalse(captured["kwargs"].get("headless_needs_display"))

    def test_launch_krita_headless_needs_display(self):
        captured = {}

        class DummyProc:
            def poll(self):
                return None

        def fake_launch_app(*args, **kwargs):
            captured["args"] = args
            captured["kwargs"] = kwargs
            return DummyProc()

        old = (srv.KRITA_MODE, srv._launch_app)
        srv.KRITA_MODE, srv._launch_app = "headless", fake_launch_app
        try:
            srv._launch_krita()
        finally:
            srv.KRITA_MODE, srv._launch_app = old
        self.assertEqual(captured["kwargs"].get("display_mode"), "headless")
        self.assertTrue(captured["kwargs"].get("headless_needs_display"))

    def test_gimp_paint_strokes_payload(self):
        srv.paint_strokes([[1, 2], [30, 40], [60, 20]], "#ff0000", brush_size=7,
                          brush_name="2. Block 01", hardness=0.5, opacity=80)
        code = self.bridge.last_payload["code"]
        self.assertIn("get_by_name('2. Block 01')", code)
        self.assertIn("context_set_brush_hardness(0.5)", code)
        self.assertIn("paintbrush_default", code)
        self.assertIn("[1.0, 2.0, 30.0, 40.0, 60.0, 20.0]", code)
        with self.assertRaises(ValueError):
            srv.paint_strokes([[1, 2]])
        with self.assertRaises(ValueError):
            srv.paint_strokes([[1, 2], [3, 4]], hardness=2.0)

    def test_krita_brush_and_animation_payloads(self):
        old_port, old_auto = srv.KRITA_PORT, srv.KRITA_AUTOSTART
        srv.KRITA_PORT, srv.KRITA_AUTOSTART = srv.GIMP_PORT, False
        try:
            srv.krita_paint_strokes([[1, 2], [30, 40]], "#00ff00", brush_size=9,
                                    brush="chalk", opacity=60)
            code = self.bridge.last_payload["code"]
            self.assertIn("paint_polyline", code)
            self.assertIn("'chalk'", code)
            with self.assertRaises(ValueError):
                srv.krita_paint_strokes([[1, 2], [3, 4]], brush="bogus")
            srv.krita_create_animation(320, 240, fps=12, frame_count=24, name="Anim")
            code = self.bridge.last_payload["code"]
            self.assertIn("setFramesPerSecond(12)", code)
            self.assertIn("enableAnimation()", code)
            srv.krita_export_frames("/tmp/krita_frames_test", document="Anim")
            self.assertEqual(self.bridge.last_payload["type"], "export_animation_frames")
            with self.assertRaises(ValueError):
                srv.krita_import_frames(["/nonexistent/frame.png"])
        finally:
            srv.KRITA_PORT, srv.KRITA_AUTOSTART = old_port, old_auto

    def test_gimp_paint_methods_and_brush_list(self):
        srv.paint_strokes([[1, 2], [30, 40]], paint_method="eraser")
        self.assertIn("eraser_default", self.bridge.last_payload["code"])
        srv.paint_strokes([[1, 2], [30, 40]], dynamics_name="Pressure Size")
        self.assertIn("context_set_dynamics_name('Pressure Size')", self.bridge.last_payload["code"])
        with self.assertRaises(ValueError):
            srv.paint_strokes([[1, 2], [3, 4]], paint_method="laser")
        srv.list_gimp_brushes()
        self.assertIn("brushes_get_list", self.bridge.last_payload["code"])

    def test_krita_native_and_erase_payloads(self):
        old_port, old_auto = srv.KRITA_PORT, srv.KRITA_AUTOSTART
        srv.KRITA_PORT, srv.KRITA_AUTOSTART = srv.GIMP_PORT, False
        try:
            srv.krita_paint_strokes([[1, 2], [30, 40]], "#ff0000", brush_size=12,
                                    engine="native", preset_name="b) Basic-5 Size", pressure=0.8)
            code = self.bridge.last_payload["code"]
            self.assertIn("paint_native_line", code)
            self.assertIn("setCurrentBrushPreset", code)
            with self.assertRaises(ValueError):
                srv.krita_paint_strokes([[1, 2], [3, 4]], engine="teleport")
            srv.krita_erase_strokes([[1, 2], [30, 40]], brush_size=20)
            self.assertIn("erase_polyline", self.bridge.last_payload["code"])
        finally:
            srv.KRITA_PORT, srv.KRITA_AUTOSTART = old_port, old_auto

    def test_inspect_canvas_returns_image(self):
        content = srv.inspect_canvas()
        self.assertEqual(len(content), 1)
        self.assertEqual(content[0].type, "image")
        # mcp v1 exposes mimeType, v2 renamed the attribute to mime_type.
        self.assertEqual(getattr(content[0], "mime_type", None) or content[0].mimeType, "image/png")
        self.assertEqual(base64.b64decode(content[0].data), PNG_1X1)

    def _dead_port(self):
        dead = socket.socket()
        dead.bind(("127.0.0.1", 0))
        port = dead.getsockname()[1]
        dead.close()
        return port

    def test_connection_refused_is_error_dict(self):
        old_port, old_auto = srv.GIMP_PORT, srv.AUTOSTART
        srv.GIMP_PORT, srv.AUTOSTART = self._dead_port(), False
        try:
            res = json.loads(srv.gimp_ping())
        finally:
            srv.GIMP_PORT, srv.AUTOSTART = old_port, old_auto
        self.assertEqual(res["status"], "error")
        self.assertIn("Cannot connect", res["error"])
        self.assertIn("disabled", res["error"])

    def test_autostart_launches_bridge_and_retries(self):
        port = self._dead_port()
        listener = socket.socket()
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)

        class DummyProc:
            def poll(self):
                return None

        def fake_launch():
            listener.bind(("127.0.0.1", port))
            listener.listen(5)

            def serve():
                while True:
                    try:
                        conn, _ = listener.accept()
                    except OSError:
                        return
                    try:
                        with conn:
                            # Port probes connect and close without sending;
                            # tolerate them and keep serving real requests.
                            (n,) = _HEADER.unpack(_recv_exact(conn, 4))
                            _recv_exact(conn, n)
                            body = json.dumps({"status": "ok", "version": "fake"}).encode()
                            conn.sendall(_HEADER.pack(len(body)) + body)
                    except (ConnectionError, OSError, struct.error):
                        continue

            threading.Thread(target=serve, daemon=True).start()
            return DummyProc()

        old = (srv.GIMP_PORT, srv.AUTOSTART, srv._launch_gimp, srv._autostart_proc)
        srv.GIMP_PORT, srv.AUTOSTART = port, True
        srv._launch_gimp, srv._autostart_proc = fake_launch, None
        try:
            res = json.loads(srv.gimp_ping())
        finally:
            srv.GIMP_PORT, srv.AUTOSTART, srv._launch_gimp, srv._autostart_proc = old
            listener.close()
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["version"], "fake")

    def test_autostart_relaunches_when_previous_proc_dead(self):
        # Regression: pooled server remembered a dead GIMP Popen and
        # waited on it forever instead of launching a fresh one.
        port = self._dead_port()
        listener = socket.socket()
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)

        class DeadProc:
            def poll(self):
                return -9

        class LiveProc:
            def poll(self):
                return None

        def fake_launch():
            listener.bind(("127.0.0.1", port))
            listener.listen(5)

            def serve():
                while True:
                    try:
                        conn, _ = listener.accept()
                    except OSError:
                        return
                    try:
                        with conn:
                            (n,) = _HEADER.unpack(_recv_exact(conn, 4))
                            _recv_exact(conn, n)
                            body = json.dumps({"status": "ok", "version": "fake2"}).encode()
                            conn.sendall(_HEADER.pack(len(body)) + body)
                    except (ConnectionError, OSError, struct.error):
                        continue

            threading.Thread(target=serve, daemon=True).start()
            return LiveProc()

        old = (srv.GIMP_PORT, srv.AUTOSTART, srv._launch_gimp, srv._autostart_proc)
        srv.GIMP_PORT, srv.AUTOSTART = port, True
        srv._launch_gimp = fake_launch
        srv._autostart_proc = DeadProc()
        try:
            res = json.loads(srv.gimp_ping())
        finally:
            srv.GIMP_PORT, srv.AUTOSTART, srv._launch_gimp, srv._autostart_proc = old
            listener.close()
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["version"], "fake2")

    def test_autostart_failure_reports_timeout(self):
        class DeadProc:
            def poll(self):
                return 0

        old = (srv.GIMP_PORT, srv.AUTOSTART, srv.AUTOSTART_TIMEOUT,
               srv._launch_gimp, srv._autostart_proc)
        srv.GIMP_PORT, srv.AUTOSTART, srv.AUTOSTART_TIMEOUT = self._dead_port(), True, 1.0
        srv._launch_gimp = lambda: DeadProc()
        srv._autostart_proc = None
        try:
            res = json.loads(srv.gimp_ping())
        finally:
            (srv.GIMP_PORT, srv.AUTOSTART, srv.AUTOSTART_TIMEOUT,
             srv._launch_gimp, srv._autostart_proc) = old
        self.assertEqual(res["status"], "error")
        self.assertIn("did not listen", res["error"])

    # --- validation (no bridge traffic needed) ---

    def test_validation(self):
        with self.assertRaises(ValueError):
            srv.create_canvas(0, 10)
        with self.assertRaises(ValueError):
            srv.create_canvas(10, 10, background_hex="red")
        with self.assertRaises(ValueError):
            srv.create_canvas(10, 10, background_hex="#12345")
        with self.assertRaises(ValueError):
            srv.run_gimp_python("   ")
        with self.assertRaises(ValueError):
            srv.import_image_as_layer("/nonexistent/nope.png")
        with self.assertRaises(ValueError):
            srv.save_image("/tmp/x.bmp")
        with self.assertRaises(ValueError):
            srv.rotate_image(45)
        with self.assertRaises(ValueError):
            srv.add_layer(fill="sparkles")
        with self.assertRaises(ValueError):
            srv.add_text_layer("  ")
        with self.assertRaises(ValueError):
            srv.add_layer(opacity=150)
        with self.assertRaises(ValueError):
            srv.set_layer_properties(1, 2, opacity=150)


if __name__ == "__main__":
    unittest.main()
