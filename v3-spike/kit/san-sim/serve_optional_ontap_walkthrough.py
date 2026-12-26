"""Opt-in loopback-only server for the standalone synthetic ONTAP walkthrough.

Never mounts in Enterprise/GAMMA; never serves the working directory or receipts.
"""
from __future__ import annotations

import argparse
import html
import json
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from gamma_storage_catalog import view
from multivendor_catalog import catalog
from serve_storage_catalog import CATALOG_CSP, playback_modules

HERE = Path(__file__).resolve().parent
TIMELINE = HERE / "observed_source_timeline.html"
HOST = "127.0.0.1"
COCKPIT_URL = None  # Configured opt-in at startup, never inferred from Enterprise.



# Only these packaged assets are public. No directory listing or user-provided files.
STORAGE = {
    "/ontap": ((HERE / "ontap-play.html").read_bytes(), "text/html; charset=utf-8"),
    "/gamma_observed_e17.js": ((HERE / "gamma_observed_e17.js").read_bytes(), "text/javascript; charset=utf-8"),
    "/storage": ((HERE / "gamma-storage-catalog.html").read_bytes(), "text/html; charset=utf-8"),
    "/gamma-storage-view.json": (json.dumps(view(catalog()), sort_keys=True).encode(), "application/json"),
    **{url: (body, "text/javascript; charset=utf-8") for url, body in playback_modules(HERE).items()},
}


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path in STORAGE:
            self._send(200, *STORAGE[self.path])
        elif self.path == "/launch":
            cockpit = ('<a href="' + html.escape(COCKPIT_URL, quote=True)
                       + '" rel="noopener noreferrer">Ouvrir le cockpit GAMMA</a>'
                       if COCKPIT_URL else '<p>Adresse du cockpit GAMMA non configurée.</p>')
            page = ('<!doctype html><html lang="fr"><meta charset="utf-8">'
                    '<meta name="viewport" content="width=device-width,initial-scale=1">'
                    '<title>AIOps Demo ONTAP — accès optionnel</title>'
                    '<style>body{background:#091320;color:#edf5ff;font:17px/1.5 system-ui;margin:6vh auto;'
                    'max-width:980px;padding:24px}a{color:#8cd8ff}section{padding:20px 26px;background:#102338;'
                    'border:1px solid #2c4157;border-radius:14px;margin:16px 0}h2{margin:0;font-size:21px}'
                    'small{color:#63e2cf}p{color:#becfe4;margin:8px 0}</style>'
                    '<body><main><small>AIOps V3 · Simulateur de stockage</small>'
                    '<h1>Extension Demo ONTAP — données synthétiques</h1>'
                    '<section><h2><a href="/ontap">Jouer la perte de chemin ONTAP</a></h2>'
                    '<p>Simulez la perte puis le retour du chemin A. Aucun fichier à importer.</p></section>'
                    '<section><h2><a href="/storage">Explorer les 42 scénarios de stockage</a></h2>'
                    '<p>Choisissez une baie bloc ou un NAS. Simulez une panne, puis comparez les mesures '
                    'pendant la reprise. Les archives ONTAP restent dans votre navigateur.</p></section>'
                    '<section><h2><a href="/">Ouvrir la chronologie ONTAP hors ligne</a></h2>'
                    '<p>Chargez un parcours local ou un reçu et ses symptômes pour examiner les trois phases.</p></section>'
                    '<section><h2>Cockpit GAMMA</h2>'
                    '<p>Ce parcours est indépendant du cœur Enterprise. '
                    'Il ne donne aucun droit de lecture sur les Run ou Evidence Enterprise.</p>'
                    + cockpit + '</section>'
                    '<p>Les autorisations tenant/Run restent contrôlées uniquement '
                    'par Enterprise. Aucun jeton ni preuve Enterprise ici.</p>'
                    '</main></body></html>')
            self._send(200, page.encode("utf-8"), "text/html; charset=utf-8")
        elif self.path == "/healthz":
            self._send(200, b'{"state":"OPTIONAL_DEMO_ONLY","enterprise_connected":false}', "application/json")
        elif self.path in ("/", "/observed_source_timeline.html"):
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
        self.send_header("Content-Security-Policy", CATALOG_CSP if self.path in ("/storage", "/ontap") else "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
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
