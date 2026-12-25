"""Opt-in loopback-only server for the standalone synthetic ONTAP walkthrough.

Never mounts in Enterprise/GAMMA; never serves the working directory or receipts.
"""
from __future__ import annotations

import argparse
import html
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
TIMELINE = HERE / "observed_source_timeline.html"
HOST = "127.0.0.1"
COCKPIT_URL = None  # Configured opt-in at startup, never inferred from Enterprise.



class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        path = urlsplit(self.path)
        if path.path == "/launch" and not path.query:
            cockpit = ('<a href="' + html.escape(COCKPIT_URL, quote=True)
                       + '" rel="noopener noreferrer">Ouvrir le cockpit GAMMA</a>'
                       if COCKPIT_URL else '<p>Adresse du cockpit GAMMA non configurée.</p>')
            page = ('<!doctype html><html lang="fr"><meta charset="utf-8">'
                    '<meta name="viewport" content="width=device-width,initial-scale=1">'
                    '<title>AIOps Demo ONTAP — accès optionnel</title>'
                    '<body><main><h1>Extension Demo ONTAP — données synthétiques</h1>'
                    '<p>Ce parcours est indépendant du cœur Enterprise. '
                    'Il ne donne aucun droit de lecture sur les Run ou Evidence Enterprise.</p>'
                    '<p><a href="/">Ouvrir la chronologie ONTAP hors ligne</a></p>'
                    '<p>' + cockpit + '</p>'
                    '<p>Les autorisations tenant/Run restent contrôlées uniquement '
                    'par Enterprise. Aucun jeton ni preuve Enterprise ici.</p>'
                    '</main></body></html>')
            self._send(200, page.encode("utf-8"), "text/html; charset=utf-8")
        elif path.path == "/healthz" and not path.query:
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
    parser.add_argument("--bind-host", choices=(HOST, "0.0.0.0"), default=HOST,
                        help="0.0.0.0 only inside an isolated container with host-loopback port publication")
    parser.add_argument("--cockpit-url", help="Optional absolute HTTPS cockpit URL (navigation only)")
    args = parser.parse_args()
    global COCKPIT_URL
    if args.cockpit_url:
        parsed = urllib.parse.urlsplit(args.cockpit_url)
        if (parsed.scheme != "https" or not parsed.netloc or parsed.username
                or parsed.password or parsed.query or parsed.fragment
                or parsed.path not in ("", "/")):
            parser.error("--cockpit-url must be an HTTPS origin without credentials, path, query or fragment")
        COCKPIT_URL = args.cockpit_url
    if not 1024 <= args.port <= 65535:
        parser.error("port must be 1024..65535")
    with ThreadingHTTPServer((args.bind_host, args.port), Handler) as server:
        print(f"OPTIONAL_DEMO_ONLY bind={args.bind_host}:{args.port}", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
