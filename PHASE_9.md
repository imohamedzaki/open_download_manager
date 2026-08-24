# Phase 9 — Advanced Download Engine & Compatibility

Phase 9 focuses on the part that determines whether ODM behaves like a mature download manager under real network conditions.

## New engine capabilities

- `urllib3` connection pooling and HTTP keep-alive reuse
- adaptive connection scaling by file size
- dynamic range chunking: more chunks than active workers, allowing fast workers to take the next available chunk
- configurable fixed-segment compatibility mode
- retry policy for HTTP 408, 425, 429, 500, 502, 503 and 504
- exponential backoff with jitter
- `Retry-After` support
- HTTP 416 resume recovery / remote-file-change detection
- ETag / Last-Modified / size validation before resume
- disk-space preflight
- optional final-file preallocation
- collision-safe filenames (`file.zip`, `file (1).zip`, ...)
- HTTP Basic authentication
- HTTP / HTTPS proxy support
- SOCKS4 / SOCKS5 proxy support through PySocks
- proxy Basic authentication
- MD5 / SHA1 / SHA256 / SHA512 verification
- improved RFC 5987 `filename*=` parsing

## Security

Passwords are session-only. HTTP Basic passwords and proxy passwords are not written to `odm.db`.

## Compatibility

The existing Phase 8 database is migrated automatically. Browser integration, media engine, scheduler, queues and modern GUI remain available.
