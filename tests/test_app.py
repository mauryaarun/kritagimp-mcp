"""Tests for the KritaGIMP Image Studio web app (skipped without fastapi)."""
import os
import sys
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

try:
    from fastapi.testclient import TestClient

    import app.main as app_main
    from app.scenes import spec_from_prompt
except Exception as e:  # fastapi/multipart not installed in this env
    raise unittest.SkipTest(f"app dependencies unavailable: {e}")


class TestApp(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app_main.app)

    def setUp(self):
        self._saved_env = {k: os.environ.get(k) for k in ("IMAGE_API_KEY", "OPENAI_API_KEY")}
        for k in self._saved_env:
            os.environ.pop(k, None)

    def tearDown(self):
        for k, v in self._saved_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def test_health_and_index(self):
        r = self.client.get("/api/health")
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual(body["status"], "ok")
        self.assertIn("backends", body)
        self.assertIn("generator", body)
        index = self.client.get("/")
        self.assertEqual(index.status_code, 200)
        self.assertIn("KritaGIMP Image Studio", index.text)

    def test_invalid_mode_rejected(self):
        r = self.client.post("/api/jobs", json={"prompt": "a dog", "mode": "teleport"})
        self.assertEqual(r.status_code, 422)

    def test_generate_without_provider_configured_errors(self):
        r = self.client.post("/api/jobs", json={"prompt": "a rose", "mode": "generate"})
        self.assertEqual(r.status_code, 202)
        job_id = r.json()["id"]
        deadline = time.time() + 20
        job = {}
        while time.time() < deadline:
            job = self.client.get(f"/api/jobs/{job_id}").json()
            if job["status"] in ("done", "error"):
                break
            time.sleep(0.2)
        self.assertEqual(job["status"], "error")
        self.assertIn("not configured", job["error"])

    def test_threejs_server_mode_error_path(self):
        from unittest.mock import patch

        import app.jobs as jobstore

        with patch.object(jobstore, "_run_node_renderer",
                          side_effect=RuntimeError("headless-gl unavailable (test)")):
            r = self.client.post("/api/jobs", json={
                "prompt": "an elephant in the forest", "mode": "threejs-server",
            })
            self.assertEqual(r.status_code, 202)
            job_id = r.json()["id"]
            deadline = time.time() + 20
            job = {}
            while time.time() < deadline:
                job = self.client.get(f"/api/jobs/{job_id}").json()
                if job["status"] in ("done", "error"):
                    break
                time.sleep(0.2)
        self.assertEqual(job["status"], "error")
        self.assertIn("headless-gl unavailable", job["error"])

    def test_external_threejs_job_registration(self):
        import app.jobs as jobstore

        uploads = os.path.join(jobstore.OUTPUT_DIR, "uploads")
        os.makedirs(uploads, exist_ok=True)
        path = os.path.join(uploads, "threejs_capture_test.png")
        from PIL import Image

        Image.new("RGB", (8, 8), (200, 100, 50)).save(path)
        r = self.client.post("/api/jobs/external", json={
            "prompt": "an elephant in the forest", "mode": "threejs",
            "image_path": path,
            "steps": [{"name": "build_3d_scene", "status": "done", "seconds": 0.42}],
        })
        self.assertEqual(r.status_code, 201)
        job = r.json()
        self.assertEqual(job["status"], "done")
        self.assertEqual(job["steps"][0]["seconds"], 0.42)
        img = self.client.get(job["image_url"])
        self.assertEqual(img.status_code, 200)
        bad = self.client.post("/api/jobs/external", json={
            "prompt": "x", "mode": "threejs", "image_path": "/etc/passwd", "steps": [],
        })
        self.assertEqual(bad.status_code, 422)

    def test_spec_from_prompt_keywords(self):
        dog = spec_from_prompt("a dog in a park at sunset")
        self.assertEqual(dog["kind"], "animal")
        self.assertEqual(dog["animal"], "dog")
        night = spec_from_prompt("mountain lake at night")
        self.assertEqual(night["kind"], "landscape")
        self.assertTrue(night.get("stars"))
        elephant = spec_from_prompt("an elephant in the forest")
        self.assertEqual(elephant["kind"], "animal")
        self.assertEqual(elephant["animal"], "elephant")
        house = spec_from_prompt("a blue house with a garden")
        self.assertEqual(house["kind"], "house")
        self.assertEqual(house["wall"], "#7fb6d9")


if __name__ == "__main__":
    unittest.main()
