"""In-memory job queue backed by a small thread pool."""

from __future__ import annotations

import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from .config import (
    DEFAULT_EXTENSIONS,
    DOWNLOAD_DIR,
    MAX_LOG_LINES,
    MAX_WORKERS,
    USER_AGENT,
)
from .downloader import download_file
from .models import Job
from .scraper import crawl


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class JobManager:
    def __init__(
        self,
        download_dir: Path = DOWNLOAD_DIR,
        max_workers: int = MAX_WORKERS,
    ) -> None:
        self.download_dir = Path(download_dir)
        self._jobs: dict[str, Job] = {}
        self._events: dict[str, threading.Event] = {}
        self._lock = threading.RLock()
        self._pool = ThreadPoolExecutor(
            max_workers=max_workers, thread_name_prefix="scrapper"
        )

    def create(self, options: dict) -> Job:
        job = Job(
            id=uuid.uuid4().hex[:12],
            start_url=options["url"],
            options=dict(options),
        )
        with self._lock:
            self._jobs[job.id] = job
            self._events[job.id] = threading.Event()
        self._pool.submit(self._run, job, options)
        return job

    def get(self, job_id: str) -> Job | None:
        with self._lock:
            return self._jobs.get(job_id)

    def list(self) -> list[Job]:
        with self._lock:
            jobs = list(self._jobs.values())
        return sorted(jobs, key=lambda j: j.created_at, reverse=True)

    def cancel(self, job_id: str) -> bool:
        with self._lock:
            event = self._events.get(job_id)
            job = self._jobs.get(job_id)
        if event is None or job is None:
            return False
        if job.status in {"done", "failed", "cancelled"}:
            return False
        event.set()
        self._log(job, "Cancellation requested")
        return True

    def _log(self, job: Job, message: str) -> None:
        with self._lock:
            job.log.append(f"[{_now()}] {message}")
            if len(job.log) > MAX_LOG_LINES:
                del job.log[:-MAX_LOG_LINES]

    def _update(self, job: Job, **fields) -> None:
        with self._lock:
            for key, value in fields.items():
                setattr(job, key, value)

    def _run(self, job: Job, options: dict) -> None:
        event = self._events[job.id]
        stats: dict = {}
        try:
            self._update(job, status="running", phase="crawling")
            self._log(job, f"Starting crawl: {job.start_url}")

            extensions = [
                ext.strip() for ext in options.get("extensions", "").split(",")
            ] or list(DEFAULT_EXTENSIONS)

            found = crawl(
                job.start_url,
                max_depth=int(options.get("max_depth", 1)),
                max_pages=int(options.get("max_pages", 40)),
                extensions=extensions,
                same_domain=bool(options.get("same_domain", True)),
                respect_robots=bool(options.get("respect_robots", True)),
                rate_limit=float(options.get("rate_limit", 0.5)),
                log=lambda message: self._log(job, message),
                stats=stats,
            )

            self._update(
                job,
                pages_visited=stats.get("pages_visited", 0),
                files_found=len(found),
                files=[item.to_dict() for item in found],
            )

            if options.get("dry_run"):
                self._update(
                    job,
                    status="done",
                    phase="preview only",
                    finished_at=_now(),
                )
                self._log(job, "Preview complete - nothing downloaded")
                return

            self._update(job, phase="downloading")
            download_limits: dict[str, float] = {}

            def on_progress(transferred: int, total: int | None) -> None:
                with self._lock:
                    previous = getattr(job, "_last_progress", 0)
                    job.bytes_downloaded += max(0, transferred - previous)
                    job._last_progress = transferred

            for index, item in enumerate(found, start=1):
                if event.is_set():
                    self._update(
                        job, status="cancelled", phase="stopped", finished_at=_now()
                    )
                    self._log(job, "Job cancelled")
                    return

                self._log(job, f"[{index}/{len(found)}] {item.filename}")
                job._last_progress = 0
                result = download_file(
                    item.url,
                    self.download_dir,
                    filename=item.filename,
                    overwrite=bool(options.get("overwrite", False)),
                    rate_limit=float(options.get("rate_limit", 0.5)),
                    user_agent=USER_AGENT,
                    last_request=download_limits,
                    cancel_event=event,
                    progress=on_progress,
                )

                status = result["status"]
                if status == "downloaded":
                    self._update(job, files_downloaded=job.files_downloaded + 1)
                elif status == "skipped":
                    self._update(job, files_skipped=job.files_skipped + 1)
                    self._log(job, "  Already exists, skipped")
                elif status == "cancelled":
                    self._update(
                        job, status="cancelled", phase="stopped", finished_at=_now()
                    )
                    self._log(job, "Download cancelled; partial file kept for resume")
                    return
                else:
                    self._update(job, errors=job.errors + 1)
                    self._log(job, f"  Failed: {result.get('error', 'unknown error')}")
                # Correct live byte accounting for the just-finished file.
                with self._lock:
                    job.bytes_downloaded -= getattr(job, "_last_progress", 0)
                    job.bytes_downloaded += result.get("bytes", 0)
                    job._last_progress = 0

            self._update(job, status="done", phase="finished", finished_at=_now())
            self._log(job, "Job complete")
        except Exception as exc:
            self._update(
                job, status="failed", phase="error", finished_at=_now()
            )
            self._log(job, f"Unexpected error: {exc}")

    def shutdown(self) -> None:
        self._pool.shutdown(wait=False, cancel_futures=True)
