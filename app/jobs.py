"""Job orchestration for the KritaGIMP image creation app.

Modes:
  generate          provider-only generation
  gimp / krita      procedural scene (keyword-built spec) in that app,
                    or finish a supplied base image in that app
  generate+gimp     provider generation, then GIMP finish (enhance/frame/caption)
  generate+krita    provider generation, then Krita finish

Every step is timed and recorded on the job for the UI progress view.
"""
import json
import os
import shutil
import subprocess
import threading
import time
import uuid

from app import providers, renderers
from app.scenes import spec_from_prompt

OUTPUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "outputs")
MODES = ("generate", "gimp", "krita", "generate+gimp", "generate+krita", "threejs-server")

_jobs = {}
_jobs_lock = threading.Lock()


def _now():
    return time.strftime("%H:%M:%S")


def create_job(prompt, mode, base_image=None, caption=None, frame=True):
    job = {
        "id": uuid.uuid4().hex[:12],
        "prompt": prompt,
        "mode": mode,
        "base_image": base_image,
        "caption": caption,
        "frame": bool(frame),
        "status": "queued",
        "steps": [],
        "error": None,
        "image_url": None,
        "created_at": _now(),
        "updated_at": _now(),
    }
    with _jobs_lock:
        _jobs[job["id"]] = job
    return job


def public_view(job):
    return {k: job[k] for k in
            ("id", "prompt", "mode", "status", "steps", "error", "image_url", "created_at", "updated_at")}


def list_jobs(limit=24):
    with _jobs_lock:
        jobs = sorted(_jobs.values(), key=lambda j: j["created_at"], reverse=True)
    return [public_view(j) for j in jobs[:limit]]


def get_job(job_id):
    with _jobs_lock:
        job = _jobs.get(job_id)
    return public_view(job) if job else None


def create_completed_job(prompt, mode, image_path, steps=None):
    """Register an externally rendered image (e.g. in-browser Three.js capture) as a done job."""
    job = create_job(prompt=prompt, mode=mode, base_image=image_path)
    dest = os.path.join(OUTPUT_DIR, f"{job['id']}.png")
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    shutil.copyfile(image_path, dest)
    clean_steps = []
    for s in steps or []:
        if not isinstance(s, dict) or "name" not in s:
            continue
        clean_steps.append({
            "name": str(s["name"])[:80],
            "status": str(s.get("status", "done")),
            "seconds": round(float(s["seconds"]), 2) if isinstance(s.get("seconds"), (int, float)) else None,
            "note": str(s["note"])[:200] if s.get("note") else None,
        })
    job["steps"] = clean_steps
    job["status"] = "done"
    job["image_url"] = f"/api/jobs/{job['id']}/image"
    job["updated_at"] = _now()
    return job


def image_path_for(job_id):
    path = os.path.join(OUTPUT_DIR, f"{job_id}.png")
    return path if os.path.exists(path) else None


class _Stepper:
    def __init__(self, job):
        self.job = job

    def __call__(self, name, fn):
        entry = {"name": name, "status": "running", "seconds": None, "note": None}
        self.job["steps"].append(entry)
        self.job["updated_at"] = _now()
        t0 = time.perf_counter()
        try:
            result = fn()
            # finish_* uses step() for skipped notes returning a str
            if isinstance(result, str) and name == "add_caption":
                entry["note"] = result
            entry["status"] = "done"
            return result
        except Exception:
            entry["status"] = "error"
            raise
        finally:
            entry["seconds"] = round(time.perf_counter() - t0, 2)
            self.job["updated_at"] = _now()


def _run_node_renderer(prompt, out_path):
    """Render a Three.js scene headlessly in Node (gl, Chrome fallback). Returns parsed timing dict."""
    node = shutil.which("node")
    if not node:
        raise RuntimeError("Node.js not found on PATH; install Node >= 18 (or use the browser Three.js mode)")
    script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "three_render", "render.mjs")
    cmd = [node, script, "--prompt", prompt, "--out", out_path,
           "--width", "800", "--height", "600", "--engine", "auto"]
    # headless-gl (ANGLE) still wants an X display to initialize EGL on
    # this platform; give the child a private Xvfb when none is set.
    env = dict(os.environ)
    xvfb_proc = None
    try:
        if not env.get("DISPLAY"):
            import kritagimp_mcp.server as _srv

            disp = _srv._free_display()
            if disp and shutil.which("Xvfb"):
                xvfb_proc = subprocess.Popen(
                    ["Xvfb", disp, "-screen", "0", "1280x800x24"],
                    stdout=open("/tmp/three_xvfb.log", "ab"),
                    stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                    start_new_session=True,
                )
                env["DISPLAY"] = disp
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=600, env=env)
    finally:
        if xvfb_proc is not None:
            xvfb_proc.kill()
    if proc.returncode != 0 or not os.path.exists(out_path):
        tail = (proc.stderr or proc.stdout or "")[-600:]
        raise RuntimeError(
            f"headless Three.js render failed (install deps with: cd app/three_render && npm install): {tail}"
        )
    info = {}
    for line in reversed((proc.stdout or "").splitlines()):
        line = line.strip()
        if line.startswith("{"):
            try:
                info = json.loads(line)
                break
            except ValueError:
                continue
    return info


def run_job(job_id):
    with _jobs_lock:
        job = _jobs.get(job_id)
    if job is None:
        return
    job["status"] = "running"
    job["updated_at"] = _now()
    step = _Stepper(job)
    out_path = os.path.join(OUTPUT_DIR, f"{job_id}.png")
    try:
        mode = job["mode"]
        base = job["base_image"]
        if mode in ("generate", "generate+gimp", "generate+krita") and not base:
            def _gen():
                raw = providers.generate_image_bytes(job["prompt"])
                base_path = os.path.join(OUTPUT_DIR, f"{job_id}_base.png")
                renderers.save_generated(raw, base_path)
                return base_path

            base = step("generate_image", _gen)
            job["base_image"] = base

        if mode == "threejs-server":
            info = step("render_threejs_headless", lambda: _run_node_renderer(job["prompt"], out_path))
            if isinstance(info, dict) and info:
                job["steps"][-1]["note"] = (
                    f"engine={info.get('engine')} build={info.get('build_ms', 0) / 1000:.2f}s "
                    f"render={info.get('render_ms', 0) / 1000:.2f}s"
                )
        elif mode == "generate":
            step("finalize", lambda: renderers.save_generated(open(base, "rb").read(), out_path))
        elif mode in ("gimp", "generate+gimp"):
            if base:
                renderers.finish_gimp(base, out_path, job["caption"], job["frame"], step)
            else:
                spec = spec_from_prompt(job["prompt"])
                renderers.render_gimp_procedural(spec, out_path, step)
        elif mode in ("krita", "generate+krita"):
            if base:
                renderers.finish_krita(base, out_path, job["caption"], job["frame"], step)
            else:
                spec = spec_from_prompt(job["prompt"])
                renderers.render_krita_procedural(spec, out_path, step)
        job["status"] = "done"
        job["image_url"] = f"/api/jobs/{job['id']}/image"
    except Exception as e:
        job["status"] = "error"
        job["error"] = str(e)
    finally:
        job["updated_at"] = _now()
