from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import random
import socket
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from odm.core.downloader import Downloader


class RangeHandler(BaseHTTPRequestHandler):
    payload = b""
    fail_every = 0
    requests_seen = 0

    def log_message(self, format, *args):
        return

    def do_HEAD(self):
        self.send_response(200)
        self.send_header("Content-Length", str(len(self.payload)))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("ETag", '"stress-suite-etag"')
        self.end_headers()

    def do_GET(self):
        type(self).requests_seen += 1

        if self.fail_every and type(self).requests_seen % self.fail_every == 0:
            self.send_response(503)
            self.send_header("Retry-After", "0")
            self.end_headers()
            return

        data = self.payload
        range_header = self.headers.get("Range")

        if range_header:
            spec = range_header.split("=", 1)[1]
            start_text, end_text = spec.split("-", 1)
            start = int(start_text or 0)
            end = int(end_text or len(data) - 1)
            end = min(end, len(data) - 1)
            chunk = data[start:end + 1]

            self.send_response(206)
            self.send_header("Content-Length", str(len(chunk)))
            self.send_header(
                "Content-Range",
                f"bytes {start}-{end}/{len(data)}",
            )
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("ETag", '"stress-suite-etag"')
            self.end_headers()
            self.wfile.write(chunk)
            return

        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("ETag", '"stress-suite-etag"')
        self.end_headers()
        self.wfile.write(data)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--size-mb", type=int, default=32)
    parser.add_argument("--connections", type=int, default=16)
    parser.add_argument("--fail-every", type=int, default=0)
    args = parser.parse_args()

    random.seed(7)
    payload = os.urandom(args.size_mb * 1024 * 1024)

    RangeHandler.payload = payload
    RangeHandler.fail_every = max(0, args.fail_every)
    RangeHandler.requests_seen = 0

    server = ThreadingHTTPServer(("127.0.0.1", 0), RangeHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    url = f"http://127.0.0.1:{server.server_port}/stress.bin"

    try:
        with tempfile.TemporaryDirectory() as tmp:
            downloader = Downloader(
                connections=max(1, min(32, args.connections)),
                max_retries=8,
            )
            task = downloader.prepare_task(url, tmp)
            output = downloader.download(task, overwrite=True)

            source_hash = hashlib.sha256(payload).hexdigest()
            output_hash = hashlib.sha256(output.read_bytes()).hexdigest()

            result = {
                "bytes": len(payload),
                "connections": args.connections,
                "requests": RangeHandler.requests_seen,
                "sha256_match": source_hash == output_hash,
                "status": task.status.value,
            }

            print(json.dumps(result, indent=2))

            if source_hash != output_hash:
                raise SystemExit(2)
    finally:
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    main()
