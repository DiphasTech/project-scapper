"""Breadth-first page crawler that collects downloadable file URLs.

This is deliberately source-agnostic: there is no site-specific logic, no
ad bypass and no DRM handling. It follows ordinary links and static assets
within the scope you give it, and respects robots.txt by default.
"""

from __future__ import annotations

import time
from collections import deque
from urllib.parse import urljoin, urlsplit

import httpx
from bs4 import BeautifulSoup

from .config import DEFAULT_EXTENSIONS, REQUEST_TIMEOUT, USER_AGENT
from .models import FoundFile
from .robots import RobotsCache
from .utils import extension_of, filename_from_url, host_of, normalize_url

_PAGE_ATTRIBUTES = (
    ("a", "href"),
    ("area", "href"),
    ("img", "src"),
    ("video", "src"),
    ("source", "src"),
    ("audio", "src"),
    ("iframe", "src"),
)


def _say(log, message: str) -> None:
    if log:
        log(message)


def _throttle(last_request: dict[str, float], host: str, delay: float) -> None:
    if delay <= 0:
        return
    wait = delay - (time.monotonic() - last_request.get(host, 0.0))
    if wait > 0:
        time.sleep(wait)
    last_request[host] = time.monotonic()


def crawl(
    start_url: str,
    *,
    max_depth: int = 1,
    max_pages: int = 40,
    extensions: list[str] | None = None,
    same_domain: bool = True,
    respect_robots: bool = True,
    rate_limit: float = 0.5,
    timeout: float = REQUEST_TIMEOUT,
    user_agent: str = USER_AGENT,
    log=None,
    stats: dict | None = None,
) -> list[FoundFile]:
    """Crawl from `start_url` and return unique matching file links."""
    wanted = {
        ext if ext.startswith(".") else f".{ext}"
        for ext in (extensions or DEFAULT_EXTENSIONS)
    }
    allowed_hosts = {host_of(start_url)} if same_domain else None
    robots = RobotsCache(user_agent) if respect_robots else None
    last_request: dict[str, float] = {}

    queue: deque[tuple[str, int]] = deque([(normalize_url(start_url), 0)])
    visited: set[str] = set()
    found: dict[str, FoundFile] = {}
    pages_visited = 0

    headers = {"User-Agent": user_agent}
    with httpx.Client(headers=headers, timeout=timeout, follow_redirects=True) as client:
        while queue and pages_visited < max_pages:
            url, depth = queue.popleft()
            if url in visited:
                continue
            visited.add(url)

            parts = urlsplit(url)
            if parts.scheme not in {"http", "https"}:
                continue
            if allowed_hosts is not None and parts.netloc.lower() not in allowed_hosts:
                continue
            if robots is not None and not robots.allowed(url):
                _say(log, f"Skipped (robots.txt): {url}")
                continue

            _throttle(last_request, parts.netloc, rate_limit)
            try:
                response = client.get(url)
            except Exception as exc:
                _say(log, f"Fetch failed: {url} ({exc})")
                continue
            if response.status_code >= 400:
                _say(log, f"HTTP {response.status_code}: {url}")
                continue

            content_type = response.headers.get("content-type", "").lower()
            if "html" not in content_type and not content_type.startswith("text/"):
                if extension_of(url) in wanted:
                    found.setdefault(
                        url,
                        FoundFile(url, filename_from_url(url), url),
                    )
                continue

            pages_visited += 1
            soup = BeautifulSoup(response.text, "html.parser")

            for tag, attribute in _PAGE_ATTRIBUTES:
                for element in soup.find_all(tag):
                    raw = element.get(attribute)
                    if not raw:
                        continue
                    target = normalize_url(urljoin(url, raw))
                    parsed = urlsplit(target)
                    if parsed.scheme not in {"http", "https"}:
                        continue
                    if allowed_hosts is not None and parsed.netloc.lower() not in allowed_hosts:
                        continue

                    if extension_of(target) in wanted:
                        found.setdefault(
                            target,
                            FoundFile(target, filename_from_url(target), url),
                        )
                    elif depth < max_depth and target not in visited:
                        queue.append((target, depth + 1))

    _say(log, f"Crawl finished: {pages_visited} pages, {len(found)} files found")
    if stats is not None:
        stats["pages_visited"] = pages_visited
    return list(found.values())
