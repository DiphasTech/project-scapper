"""Data structures shared between the API and the worker threads."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass
class FoundFile:
    url: str
    filename: str
    source_page: str

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Job:
    id: str
    start_url: str
    options: dict
    status: str = "queued"  # queued | running | done | failed | cancelled
    phase: str = ""
    pages_visited: int = 0
    files_found: int = 0
    files_downloaded: int = 0
    files_skipped: int = 0
    bytes_downloaded: int = 0
    errors: int = 0
    files: list[dict] = field(default_factory=list)
    log: list[str] = field(default_factory=list)
    created_at: str = field(default_factory=_now)
    finished_at: str | None = None

    def to_dict(self) -> dict:
        data = asdict(self)
        # Keep the API payload compact for the polling UI.
        data["log"] = self.log[-60:]
        return data
