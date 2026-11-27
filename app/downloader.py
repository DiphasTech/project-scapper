"""Streaming file downloader with resume support and atomic completion."""

from __future__ import annotations

import time
from pathlib import Path

import httpx

from .config import CHUNK_SIZE, REQUEST_TIMEOUT, USER_AGENT
from .utils import (
    filename_from_disposition,
    filename_from_url,
    host_of,
    safe_filename,
    unique_path,
)


def _throttle(last_request: dict[str, float], host: str, delay: float) -> None:
    if delay <= 0:
        return
    wait = delay - (time.monotonic() - last_request.get(host, 0.0))
    if wait > 0:
        time.sleep(wait)
    last_request[host] = time.monotonic()


def download_file(
    url: str,
    destination: Path,
    *,
    filename: str | None = None,
    overwrite: bool = False,
    rate_limit: float = 0.0,
    timeout: float = REQUEST_TIMEOUT,
    user_agent: str = USER_AGENT,
    max_bytes: int | None = None,
    cancel_event=None,
    progress=None,
    last_request: dict[str, float] | None = None,
) -> dict:
    """Download one URL into `destination`.

    A ``.part`` file is kept on failure so interrupted downloads can resume
    on the next run. Returns a small status dictionary; ordinary network
    errors are reported rather than raised.
    """
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    last_request = last_request if last_request is not None else {}

    with httpx.Client(
        headers={"User-Agent": user_agent}, timeout=timeout, follow_redirects=True
    ) as client:
        # Optional HEAD gives us a better filename; tolerate servers that
        # don't implement it.
        disposition_name = None
        try:
            head = client.head(url)
            if head.status_code < 400:
                disposition_name = filename_from_disposition(
                    head.headers.get("content-disposition")
                )
        except Exception:
            pass

        name = safe_filename(filename or disposition_name or filename_from_url(url))
        final = destination / name if overwrite else unique_path(destination, name)
        if final.exists() and not overwrite:
            return {"status": "skipped", "path": str(final), "bytes": 0}

        part = final.with_name(final.name + ".part")
        transferred = 0
        existing = 0

        for attempt in range(2):
            existing = part.stat().st_size if part.exists() else 0
            headers = {"Range": f"bytes={existing}-"} if existing else {}
            _throttle(last_request, host_of(url), rate_limit)

            try:
                with client.stream("GET", url, headers=headers) as response:
                    if response.status_code == 416 and existing and attempt == 0:
                        # Server cannot resume this file: start over.
                        part.unlink(missing_ok=True)
                        continue
                    if response.status_code not in (200, 206):
                        return {
                            "status": "error",
                            "error": f"HTTP {response.status_code}",
                            "bytes": 0,
                        }

                    appending = response.status_code == 206 and existing > 0
                    transferred = existing if appending else 0
                    base = existing if appending else 0
                    mode = "ab" if appending else "wb"

                    length_header = response.headers.get("content-length")
                    total = base + int(length_header) if length_header else None
                    if max_bytes is not None and total and total > max_bytes:
                        return {
                            "status": "error",
                            "error": f"File too large ({total} > {max_bytes})",
                            "bytes": 0,
                        }

                    with part.open(mode) as handle:
                        for chunk in response.iter_bytes(CHUNK_SIZE):
                            if cancel_event is not None and cancel_event.is_set():
                                return {
                                    "status": "cancelled",
                                    "path": str(part),
                                    "bytes": transferred - base,
                                }
                            handle.write(chunk)
                            transferred += len(chunk)
                            if max_bytes is not None and transferred > max_bytes:
                                return {
                                    "status": "error",
                                    "error": "File exceeded size limit",
                                    "bytes": transferred - base,
                                }
                            if progress:
                                progress(transferred, total)
            except Exception as exc:
                return {
                    "status": "error",
                    "error": str(exc),
                    "bytes": max(0, transferred - existing),
                }
            break

        part.replace(final)
        return {
            "status": "downloaded",
            "path": str(final),
            "bytes": transferred - existing,
            "total": transferred,
        }
