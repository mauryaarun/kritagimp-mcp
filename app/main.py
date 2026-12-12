"""KritaGIMP Image Studio — FastAPI backend.

Run: ./run_app.sh   (or: uv run --with mcp --with fastapi --with uvicorn
                     --with httpx --with pillow --with python-multipart
                     python -m app.main)
Then open http://127.0.0.1:8765/
"""
import json
import os
import sys
import uuid

# Repo root on sys.path so `kritagimp_mcp` and `app` packages import
# regardless of the caller's working directory.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi import BackgroundTasks, FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

import kritagimp_mcp.server as srv
from app import jobs as jobstore
from app import providers

HERE = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(HERE, "static")

app = FastAPI(title="KritaGIMP Image Studio")


@app.get("/")
def index():
    return FileResponse(os.path.join(STATIC_DIR, "index.html"))


@app.get("/api/health")
def health():
    try:
        backends = json.loads(srv.backends_status())
    except Exception as e:
        backends = {"status": "error", "error": str(e)}
    return {"status": "ok", "backends": backends, "generator": providers.provider_info()}


@app.get("/api/jobs")
def list_jobs():
    return {"jobs": jobstore.list_jobs()}


@app.post("/api/jobs", status_code=202)
def create_job(payload: dict, background: BackgroundTasks):
    mode = payload.get("mode", "gimp")
    if mode not in jobstore.MODES:
        raise HTTPException(422, f"mode must be one of {jobstore.MODES}")
    prompt = (payload.get("prompt") or "").strip()
    if not prompt and not payload.get("base_image"):
        raise HTTPException(422, "prompt (or a base image) is required")
    job = jobstore.create_job(
        prompt=prompt,
        mode=mode,
        base_image=payload.get("base_image") or None,
        caption=(payload.get("caption") or "").strip() or None,
        frame=payload.get("frame", True),
    )
    background.add_task(jobstore.run_job, job["id"])
    return jobstore.public_view(job)


@app.post("/api/jobs/external", status_code=201)
def create_external_job(payload: dict):
    """Register an image rendered elsewhere (e.g. browser Three.js capture)."""
    image_path = payload.get("image_path") or ""
    resolved = os.path.abspath(image_path)
    allowed_root = os.path.abspath(jobstore.OUTPUT_DIR)
    if not resolved.startswith(allowed_root + os.sep):
        raise HTTPException(422, "image_path must be under app/outputs (upload via /api/uploads first)")
    if not os.path.isfile(resolved):
        raise HTTPException(422, f"image file not found: {image_path}")
    job = jobstore.create_completed_job(
        prompt=(payload.get("prompt") or "").strip(),
        mode=payload.get("mode") or "threejs",
        image_path=resolved,
        steps=payload.get("steps") or [],
    )
    return jobstore.public_view(job)


@app.get("/api/jobs/{job_id}")
def get_job(job_id: str):
    view = jobstore.get_job(job_id)
    if view is None:
        raise HTTPException(404, "job not found")
    return view


@app.get("/api/jobs/{job_id}/image")
def job_image(job_id: str):
    path = jobstore.image_path_for(job_id)
    if path is None:
        raise HTTPException(404, "image not ready")
    return FileResponse(path, media_type="image/png")


@app.post("/api/uploads", status_code=201)
async def upload(file: UploadFile = File(...)):
    ext = os.path.splitext(file.filename or "")[1].lower() or ".png"
    if ext not in (".png", ".jpg", ".jpeg", ".webp"):
        raise HTTPException(422, "only .png/.jpg/.jpeg/.webp uploads are supported")
    uploads_dir = os.path.join(jobstore.OUTPUT_DIR, "uploads")
    os.makedirs(uploads_dir, exist_ok=True)
    path = os.path.join(uploads_dir, f"{uuid.uuid4().hex[:12]}{ext}")
    with open(path, "wb") as f:
        f.write(await file.read())
    return {"path": path}


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


def main():
    import uvicorn

    host = os.environ.get("APP_HOST", "127.0.0.1")
    port = int(os.environ.get("APP_PORT", "8765"))
    uvicorn.run(app, host=host, port=port)


if __name__ == "__main__":
    main()
