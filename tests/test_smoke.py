"""Self-contained smoke test: a local HTTP server, a crawl and a download.

Run with:  python -m unittest discover -s tests -v
"""

from __future__ import annotations

import tempfile
import threading
import unittest
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from app.config import USER_AGENT
from app.downloader import download_file
from app.scraper import crawl


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


class SmokeTest(unittest.TestCase):
    def test_crawl_and_download(self):
        with tempfile.TemporaryDirectory() as root:
            root_path = Path(root)
            site = root_path / "site"
            site.mkdir()
            (site / "sample.bin").write_bytes(b"hello scrapper" * 100)
            (site / "index.html").write_text(
                '<html><body><a href="/sample.bin">sample</a></body></html>'
            )

            handler = partial(QuietHandler, directory=str(site))
            server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            self.addCleanup(server.shutdown)
            self.addCleanup(server.server_close)
            self.addCleanup(thread.join, 2)

            base = f"http://127.0.0.1:{server.server_port}"

            stats: dict = {}
            found = crawl(
                f"{base}/index.html",
                extensions=[".bin"],
                max_depth=0,
                rate_limit=0,
                stats=stats,
                user_agent=USER_AGENT,
            )
            self.assertEqual(len(found), 1)
            self.assertEqual(found[0].filename, "sample.bin")
            self.assertEqual(stats["pages_visited"], 1)

            output = root_path / "downloads"
            result = download_file(
                found[0].url, output, rate_limit=0, user_agent=USER_AGENT
            )
            self.assertEqual(result["status"], "downloaded")
            self.assertEqual((output / "sample.bin").read_bytes(), (site / "sample.bin").read_bytes())

            skipped = download_file(
                found[0].url, output, rate_limit=0, user_agent=USER_AGENT
            )
            self.assertEqual(skipped["status"], "skipped")


if __name__ == "__main__":
    unittest.main()
