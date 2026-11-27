"""API integration test using FastAPI's TestClient and a local test site."""

from __future__ import annotations

import tempfile
import threading
import time
import unittest
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from fastapi.testclient import TestClient

import app.main as main
from app.jobs import JobManager


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


class ApiTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

        site = self.root / "site"
        site.mkdir()
        (site / "sample.bin").write_bytes(b"api test payload" * 50)
        (site / "index.html").write_text(
            '<html><body><a href="/sample.bin">sample</a></body></html>'
        )
        self.site = site

        handler = partial(QuietHandler, directory=str(site))
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.server.server_port}"

        self.old_manager = main.manager
        self.old_dir = main.DOWNLOAD_DIR
        main.manager = JobManager(download_dir=self.root / "downloads", max_workers=1)
        main.DOWNLOAD_DIR = self.root / "downloads"
        self.client = TestClient(main.app)

    def tearDown(self):
        self.client.close()
        main.manager.shutdown()
        main.manager = self.old_manager
        main.DOWNLOAD_DIR = self.old_dir
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(2)
        self.temp.cleanup()

    def _wait(self, job_id: str) -> dict:
        for _ in range(100):
            job = self.client.get(f"/api/jobs/{job_id}").json()
            if job["status"] in {"done", "failed", "cancelled"}:
                return job
            time.sleep(0.05)
        self.fail("Job did not finish in time")

    def test_pages_and_api(self):
        self.assertEqual(self.client.get("/api/health").json()["ok"], True)
        self.assertIn("Project Scrapper", self.client.get("/").text)

        preview = self.client.post(
            "/api/jobs",
            json={
                "url": f"{self.base}/index.html",
                "extensions": ".bin",
                "max_depth": 0,
                "rate_limit": 0,
                "dry_run": True,
            },
        )
        self.assertEqual(preview.status_code, 202)
        result = self._wait(preview.json()["id"])
        self.assertEqual(result["status"], "done")
        self.assertEqual(result["files_found"], 1)
        self.assertEqual(result["files_downloaded"], 0)
        self.assertFalse((self.root / "downloads" / "sample.bin").exists())

        real = self.client.post(
            "/api/jobs",
            json={
                "url": f"{self.base}/index.html",
                "extensions": ".bin",
                "max_depth": 0,
                "rate_limit": 0,
            },
        )
        self.assertEqual(real.status_code, 202)
        result = self._wait(real.json()["id"])
        self.assertEqual(result["status"], "done")
        self.assertEqual(result["files_downloaded"], 1)
        downloaded = self.root / "downloads" / "sample.bin"
        self.assertEqual(downloaded.read_bytes(), (self.site / "sample.bin").read_bytes())

        files = self.client.get("/api/files").json()
        self.assertEqual([file["name"] for file in files], ["sample.bin"])

        deleted = self.client.delete("/api/files/sample.bin")
        self.assertEqual(deleted.status_code, 200)
        self.assertFalse(downloaded.exists())

        invalid = self.client.post("/api/jobs", json={"url": "ftp://example.org/x"})
        self.assertEqual(invalid.status_code, 400)
        self.assertEqual(urlsplit(self.base).scheme, "http")


if __name__ == "__main__":
    unittest.main()
