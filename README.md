# Project Scrapper

A small, general-purpose **web crawler + downloader** with a local web UI.
Give it a starting URL, choose which file extensions to collect, and it will
crawl pages within your chosen scope, find matching files, and download them
with resumable streams and live progress.

It is intentionally source-agnostic. There is no site-specific parsing, no ad
bypass, and no DRM circumvention.

> **Use it responsibly.** Only crawl sites you own or have explicit permission
> to scrape, and only download content you are legally allowed to download.
> `robots.txt` is respected by default and all requests are rate-limited.

## Features

- Breadth-first crawling with configurable depth and max pages
- Domain scoping, `robots.txt` checks, per-host rate limiting
- File discovery by extension (video, audio, documents, images, archives, ...)
- Streaming downloads with `.part` files, resume support and atomic completion
- Preview mode: see what would be downloaded without saving anything
- In-memory job queue with status, logs, counters and cancellation
- Dark-themed local web UI with live polling

## Quick start

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python run.py
```

Open <http://127.0.0.1:8000>.

Files land in `downloads/` (created automatically).

## Tests

```bash
python -m unittest discover -s tests -v
```

The tests spin up a local HTTP server, so they need no external network.

## Configuration

Environment variables:

| Variable | Default | Meaning |
| --- | --- | --- |
| `SCRAPPER_DOWNLOAD_DIR` | `./downloads` | Where downloaded files are saved |
| `SCRAPPER_USER_AGENT` | `ProjectScrapper/0.1 ...` | User-Agent header |
| `SCRAPPER_MAX_WORKERS` | `4` | Concurrent background jobs |
| `SCRAPPER_REQUEST_TIMEOUT` | `20` | Per-request timeout in seconds |

## HTTP API

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/api/health` | Health check |
| `POST` | `/api/jobs` | Create and start a job |
| `GET` | `/api/jobs` | List all jobs |
| `GET` | `/api/jobs/{id}` | Job details and log |
| `POST` | `/api/jobs/{id}/cancel` | Request cancellation |
| `GET` | `/api/files` | List downloaded files |
| `DELETE` | `/api/files/{name}` | Delete a downloaded file |

Example:

```bash
curl -X POST http://127.0.0.1:8000/api/jobs \
  -H 'Content-Type: application/json' \
  -d '{"url":"https://example.org/collection","max_depth":1,"max_pages":40,"rate_limit":0.5,"dry_run":true}'
```

## Roadmap ideas

- Persistent job history (SQLite)
- Per-job download directory and naming templates
- Duplicate detection by checksum
- Auth/cookie support for authorized private sites
- CLI client for headless use

## License

MIT
