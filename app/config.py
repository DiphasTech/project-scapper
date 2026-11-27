"""Runtime configuration, mostly overridable with environment variables."""

from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

DOWNLOAD_DIR = Path(
    os.getenv("SCRAPPER_DOWNLOAD_DIR", str(BASE_DIR / "downloads"))
).expanduser().resolve()

USER_AGENT = os.getenv(
    "SCRAPPER_USER_AGENT",
    "ProjectScrapper/0.1 (+https://github.com/; polite, rate-limited crawler)",
)

MAX_WORKERS = int(os.getenv("SCRAPPER_MAX_WORKERS", "4"))
REQUEST_TIMEOUT = float(os.getenv("SCRAPPER_REQUEST_TIMEOUT", "20"))
CHUNK_SIZE = 64 * 1024

DEFAULT_EXTENSIONS = (
    ".mp4", ".mkv", ".webm", ".mov", ".avi", ".m4v", ".mpg", ".mpeg",
    ".mp3", ".m4a", ".flac", ".wav", ".ogg",
    ".pdf", ".epub", ".zip", ".tar", ".gz", ".7z",
    ".jpg", ".jpeg", ".png", ".gif", ".webp", ".svg",
    ".txt", ".csv", ".json", ".xml",
)

MAX_LOG_LINES = 250
