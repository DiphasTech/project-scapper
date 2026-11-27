"""Small helpers shared by the crawler and the downloader."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from urllib.parse import unquote, urlsplit

_INVALID_FILENAME = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_DISPOSITION_NAME = re.compile(r'filename="?([^";]+)"?', re.IGNORECASE)


def safe_filename(name: str, fallback: str = "download") -> str:
    """Turn arbitrary text into a single, filesystem-safe filename."""
    cleaned = _INVALID_FILENAME.sub("_", unquote(name))
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .")
    if not cleaned or cleaned in {".", ".."}:
        cleaned = fallback
    return cleaned[:180]


def filename_from_url(url: str) -> str:
    """Derive a filename from the URL path; hash fallback for extensionless URLs."""
    name = Path(urlsplit(url).path).name
    if not name or "." not in name:
        digest = hashlib.sha1(url.encode("utf-8")).hexdigest()[:10]
        name = f"download_{digest}.bin"
    return safe_filename(name)


def filename_from_disposition(header: str | None) -> str | None:
    if not header:
        return None
    match = _DISPOSITION_NAME.search(header)
    if not match:
        return None
    name = safe_filename(match.group(1))
    return name if name != "download" else None


def extension_of(url: str) -> str:
    return Path(urlsplit(url).path).suffix.lower()


def normalize_url(url: str) -> str:
    """Strip fragments and trailing whitespace so deduplication works."""
    parts = urlsplit(url.strip())
    return parts._replace(fragment="").geturl()


def host_of(url: str) -> str:
    return urlsplit(url).netloc.lower()


def unique_path(directory: Path, filename: str) -> Path:
    """Never overwrite an existing file silently: append -2, -3, ... instead."""
    candidate = directory / filename
    if not candidate.exists():
        return candidate
    stem, suffix = Path(filename).stem, Path(filename).suffix
    for index in range(2, 10_000):
        candidate = directory / f"{stem}-{index}{suffix}"
        if not candidate.exists():
            return candidate
    raise RuntimeError("Could not find a free filename")
