"""Opt-in loopback-only read-only Demo storage viewer; never contacts Enterprise."""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

FILES = {"/": ("gamma-storage-catalog.html", "text/html; charset=utf-8"),
         "/gamma-storage-view.json": ("gamma-storage-view.json", "application/json")}
MAX_BYTES = 2_000_000

def handler_for(directory):
    root = Path(directory).resolve()
    for name, _ in FILES.values():
        p = root / name
        if not p.is_file() or p.is_symlink() or p.stat().st_size > MAX_BYTES:
            raise ValueError(f"missing, symlinked or oversized asset: {name}")
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            entry = FILES.get(self.path)
            if entry is None:
                self.send_error(404)
                return
            name, mime = entry
            data = (root / name).read_bytes()
            if len(data) > MAX_BYTES:
                self.send_error(413)
                return
            self.send_response(200)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(data)
        def do_POST(self):
            self.send_error(405)
        def do_PUT(self):
            self.send_error(405)
        def do_DELETE(self):
            self.send_error(405)
    return Handler

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=18083)
    parser.add_argument("--directory", default=str(Path(__file__).parent))
    args = parser.parse_args()
    if not 1024 <= args.port <= 65535:
        parser.error("unprivileged loopback port required")
    with ThreadingHTTPServer(("127.0.0.1", args.port), handler_for(args.directory)) as server:
        print(f"Demo Storage (lecture seule) : http://127.0.0.1:{args.port}/", flush=True)
        server.serve_forever()

if __name__ == "__main__":
    main()
