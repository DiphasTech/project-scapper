"""FastAPI application: JSON API plus a small local web UI."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field

from . import __version__
from .config import DEFAULT_EXTENSIONS, DOWNLOAD_DIR
from .jobs import JobManager
from .utils import safe_filename

BASE_DIR = Path(__file__).resolve().parent

app = FastAPI(title="Project Scrapper", version=__version__)
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))

manager = JobManager()


class JobRequest(BaseModel):
    url: str
    max_depth: int = Field(default=1, ge=0, le=6)
    max_pages: int = Field(default=40, ge=1, le=1000)
    extensions: str = ""
    same_domain: bool = True
    respect_robots: bool = True
    rate_limit: float = Field(default=0.5, ge=0, le=30)
    dry_run: bool = False
    overwrite: bool = False


def _validate_url(value: str) -> str:
    url = value.strip()
    parts = urlsplit(url)
    if parts.scheme not in {"http", "https"} or not parts.netloc:
        raise HTTPException(
            status_code=400, detail="URL must start with http:// or https://"
        )
    return url


@app.get("/")
def index(request: Request):
    return templates.TemplateResponse(
        request,
        "index.html",
        {
            "version": __version__,
            "default_extensions": ", ".join(DEFAULT_EXTENSIONS[:12]) + ", ...",
            "download_dir": str(DOWNLOAD_DIR),
        },
    )


@app.get("/api/health")
def health():
    return {"ok": True, "version": __version__}


@app.post("/api/jobs", status_code=202)
def create_job(payload: JobRequest):
    options = payload.model_dump()
    options["url"] = _validate_url(payload.url)
    job = manager.create(options)
    return job.to_dict()


@app.get("/api/jobs")
def list_jobs():
    return [job.to_dict() for job in manager.list()]


@app.get("/api/jobs/{job_id}")
def get_job(job_id: str):
    job = manager.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return job.to_dict()


@app.post("/api/jobs/{job_id}/cancel")
def cancel_job(job_id: str):
    if not manager.cancel(job_id):
        raise HTTPException(status_code=409, detail="Job cannot be cancelled")
    return {"ok": True}


@app.get("/api/files")
def list_files():
    if not DOWNLOAD_DIR.exists():
        return []
    files = []
    for path in sorted(DOWNLOAD_DIR.iterdir()):
        if not path.is_file() or path.suffix == ".part":
            continue
        stat = path.stat()
        files.append(
            {
                "name": path.name,
                "size": stat.st_size,
                "modified": datetime.fromtimestamp(stat.st_mtime).isoformat(
                    timespec="seconds"
                ),
            }
        )
    return files


@app.delete("/api/files/{name}")
def delete_file(name: str):
    target = DOWNLOAD_DIR / safe_filename(name)
    if target.parent != DOWNLOAD_DIR or not target.is_file():
        raise HTTPException(status_code=404, detail="File not found")
    target.unlink()
    return JSONResponse({"ok": True})
