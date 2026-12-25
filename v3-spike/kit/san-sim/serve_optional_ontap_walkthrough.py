"""Opt-in loopback-only server for the standalone synthetic ONTAP walkthrough.

Never mounts in Enterprise/GAMMA; never serves the working directory or receipts.
"""
from __future__ import annotations

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
TIMELINE = HERE / "observed_source_timeline.html"
HOST = "127.0.0.1"


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        path = urlsplit(self.path)
        if path.path == "/healthz" and not path.query:
            self._send(200, b'{"state":"OPTIONAL_DEMO_ONLY","enterprise_connected":false}', "application/json")
        elif path.path in ("/", "/observed_source_timeline.html") and not path.query:
            self._send(200, TIMELINE.read_bytes(), "text/html; charset=utf-8")
        else:
            self._send(404, b"Not found", "text/plain; charset=utf-8")

    def do_HEAD(self):
        self._send(405, b"", "text/plain; charset=utf-8")

    def do_POST(self):
        self._send(405, b"", "text/plain; charset=utf-8")

    def _send(self, status, body, content_type):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
        self.end_headers()
        if body:
            self.wfile.write(body)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=18773)
    args = parser.parse_args()
    if not 1024 <= args.port <= 65535:
        parser.error("port must be 1024..65535")
    with ThreadingHTTPServer((HOST, args.port), Handler) as server:
        print(f"OPTIONAL_DEMO_ONLY http://{HOST}:{args.port}/", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
