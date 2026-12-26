"""Opt-in loopback-only read-only Demo storage viewer; never contacts Enterprise."""
import argparse
import json
from gamma_storage_catalog import SOURCE_BLOB, FAMILIES, FAULTS
from multivendor_catalog import simulator_scenario
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

FILES = {"/": ("gamma-storage-catalog.html", "text/html; charset=utf-8"),
         "/gamma-storage-view.json": ("gamma-storage-view.json", "application/json")}
MAX_BYTES = 2_000_000

MODULES = ("array-model.mjs", "nas-model.mjs", "storage-playback.mjs")
CATALOG_CSP = ("default-src 'none'; script-src 'self' 'unsafe-inline'; style-src 'unsafe-inline'; "
               "connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")


def playback_modules(root):
    assets = {}
    for name in MODULES:
        path = root / name
        if not path.is_file() or path.is_symlink() or path.stat().st_size > MAX_BYTES:
            raise ValueError(f"missing, symlinked or oversized module: {name}")
        assets["/" + name] = path.read_bytes()
    return assets


def handler_for(directory):
    root = Path(directory).resolve()
    for name, _ in FILES.values():
        p = root / name
        if not p.is_file() or p.is_symlink() or p.stat().st_size > MAX_BYTES:
            raise ValueError(f"missing, symlinked or oversized asset: {name}")
    assets = {route: (root / name).read_bytes() for route, (name, _) in FILES.items()}
    doc = json.loads(assets["/gamma-storage-view.json"].decode("utf-8"))
    if not isinstance(doc, dict) or doc.get("schema") != "aiops.gamma.demo-storage-view.v1":
        raise ValueError("invalid GAMMA storage view schema")
    if doc.get("source_blob_sha") != SOURCE_BLOB or doc.get("source_schema") != "aiops.demo.storage-catalog.v1":
        raise ValueError("unapproved storage catalog provenance")
    for flag in ("connected_to_enterprise", "enterprise_evidence_qualified",
                 "enterprise_verify_qualified", "real_io_qualified", "production_authorized"):
        if doc.get(flag) is not False:
            raise ValueError("unsupported Enterprise or physical qualification")
    if doc.get("read_only") is not True or doc.get("classification") != "MODEL_GENERATED":
        raise ValueError("invalid read-only classification")
    rows = doc.get("scenarios")
    expected = {f"storage.{family}.{profile}.{fault}" for family in FAMILIES
                for profile in FAMILIES[family] for fault in FAULTS[family]}
    if not isinstance(rows, list) or len(rows) != len(expected):
        raise ValueError("incomplete storage view")
    seen = set()
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("malformed storage scenario")
        family, profile, fault = row.get("family"), row.get("profile"), row.get("scenario")
        if family not in FAMILIES or profile not in FAMILIES[family] or fault not in FAULTS[family]:
            raise ValueError("unsupported storage scenario")
        identity = f"storage.{family}.{profile}.{fault}"
        if row.get("id") != identity or identity in seen or row.get("simulation_level") != "LOGICAL_MODEL":
            raise ValueError("invalid scenario identity")
        if any(row.get(flag) is not False for flag in
               ("real_io_qualified", "enterprise_evidence_qualified",
                "enterprise_verify_qualified", "gamma_readback_qualified")):
            raise ValueError("unsupported scenario qualification")
        engine_key = simulator_scenario(family, fault)
        if row.get("simulator_scenario", engine_key) != engine_key:
            raise ValueError("invalid simulator scenario binding")
        seen.add(identity)
    if seen != expected:
        raise ValueError("missing storage scenario")
    # Snapshot validated assets once: never serve a file swapped after validation.
    routes = dict(FILES)
    timeline = root / "observed_source_timeline.html"
    if timeline.is_file() and not timeline.is_symlink() and timeline.stat().st_size <= MAX_BYTES:
        routes["/observed_source_timeline.html"] = (timeline.name, "text/html; charset=utf-8")
        assets["/observed_source_timeline.html"] = timeline.read_bytes()
    if any((root / name).exists() or (root / name).is_symlink() for name in MODULES):
        assets.update(playback_modules(root))
        for name in MODULES:
            routes["/" + name] = (name, "text/javascript; charset=utf-8")

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            entry = routes.get(self.path)
            if entry is None:
                self.send_error(404)
                return
            name, mime = entry
            data = assets[self.path]
            if len(data) > MAX_BYTES:
                self.send_error(413)
                return
            self.send_response(200)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", CATALOG_CSP)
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
