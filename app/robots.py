"""Tiny robots.txt cache built on urllib's well-tested parser."""

from __future__ import annotations

from threading import Lock
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

import httpx

from .config import REQUEST_TIMEOUT, USER_AGENT


class RobotsCache:
    def __init__(self, user_agent: str = USER_AGENT) -> None:
        self.user_agent = user_agent
        self._parsers: dict[str, RobotFileParser | None] = {}
        self._lock = Lock()

    def allowed(self, url: str) -> bool:
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        with self._lock:
            if origin in self._parsers:
                parser = self._parsers[origin]
            else:
                parser = self._fetch(origin)
                self._parsers[origin] = parser

        # If robots.txt is missing or unreachable, there is nothing to disallow.
        if parser is None:
            return True
        return parser.can_fetch(self.user_agent, url)

    def _fetch(self, origin: str) -> RobotFileParser | None:
        try:
            response = httpx.get(
                f"{origin}/robots.txt",
                headers={"User-Agent": self.user_agent},
                timeout=min(REQUEST_TIMEOUT, 10),
                follow_redirects=True,
            )
            if response.status_code >= 400:
                return None
            parser = RobotFileParser()
            parser.parse(response.text.splitlines())
            return parser
        except Exception:
            return None
