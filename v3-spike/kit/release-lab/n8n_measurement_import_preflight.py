"""Verify the exact LAB measurement import closure; no network or Core access."""
import argparse
from contextlib import contextmanager
from hmac import compare_digest
from http.client import HTTPConnection, HTTPException
from http.server import BaseHTTPRequestHandler, HTTPServer
import os
from threading import Thread
import hashlib
import importlib
import json
from pathlib import Path, PurePosixPath
import re
import sys

LOCK_SHA256 = "f2a3ad9e906bf1f8be58aaaddaf890c22d7acc73fbe2a6a765aa6d984e5b8daa"
PROFILE = "V3_INSTALLED_N8N_MEASUREMENT_ONLY"
ENTRYPOINT = "n8n_measured_handoff"


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def bounded_file(path, limit):
    require(not path.is_symlink() and path.is_file(), "not a regular input file")
    with path.open("rb") as stream:
        raw = stream.read(limit + 1)
    require(0 < len(raw) <= limit, "invalid file size")
    return raw


def verify_sources(lock: Path, modules: Path):
    require(not modules.is_symlink() and modules.is_dir(), "invalid module mount")
    raw = bounded_file(lock, 8192)
    require(hashlib.sha256(raw).hexdigest() == LOCK_SHA256, "changed source lock")
    manifest = json.loads(raw)
    require(manifest["profile"] == PROFILE and manifest["entrypoint"] == ENTRYPOINT + ":measure_only",
            "wrong profile")
    entries = {}
    for entry in manifest["modules"]:
        path = PurePosixPath(entry["path"])
        require(path.parts[:-1] == ("v3-spike", "vertical")
                and re.fullmatch(r"[a-z][a-z0-9_]*\.py", path.name)
                and path.name not in entries, "unexpected module path")
        entries[path.name] = entry["git_blob_sha1"]
    mounted = {item.name for item in modules.iterdir()}
    require(mounted == set(entries), "module inventory differs")
    for name, expected in entries.items():
        data = bounded_file(modules / name, 262144)
        typed = b"blob " + str(len(data)).encode("ascii") + b"\0" + data
        require(hashlib.sha1(typed).hexdigest() == expected, "changed module bytes")
    return manifest, entries


def load_measure_only(lock: Path, modules: Path):
    """Load verified modules in a fresh process with a private read-only mount."""
    require(sys.flags.isolated and sys.flags.dont_write_bytecode, "run with -I -B")
    manifest, entries = verify_sources(lock, modules)
    directory = modules.resolve(strict=True)
    names = {Path(p).stem for p in entries}
    require(not names.intersection(sys.modules), "measurement module already loaded")
    sys.path.insert(0, str(directory))
    try:
        method = importlib.import_module(ENTRYPOINT).measure_only
        for name in names:
            module = sys.modules.get(name)
            require(module is not None and Path(module.__file__).resolve() == directory / (name + ".py"),
                    "unexpected import closure")
    finally:
        sys.path.remove(str(directory))
    return method, {"classification": "V3_INSTALLED_MEASUREMENT_IMPORT_PREFLIGHT_ONLY",
                    "source_sha": manifest["source_sha"], "imported_modules": len(entries),
                    "network_contacted": False, "evidence_written": False}



@contextmanager
def canonical_core_readback(run, token):
    """Offer only one bound GET path on this client's own loopback."""
    require(re.fullmatch(r"RUN-[A-F0-9]{16}", run) is not None, "invalid LAB Run")
    require(re.fullmatch(r"[a-f0-9]{64}", token) is not None, "missing LAB token")
    path = "/api/noc/runs/" + run + "/n8n-admission"
    bearer = "Bearer " + token

    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            self.request.settimeout(4)
            super().setup()

        def log_message(self, *_):
            pass

        def do_GET(self):
            supplied = self.headers.get_all("Authorization", [])
            if (self.path != path or len(supplied) != 1
                    or not compare_digest(supplied[0].encode("latin-1"), bearer.encode("ascii"))
                    or "Content-Length" in self.headers or "Transfer-Encoding" in self.headers):
                self.send_error(403)
                return
            conn = HTTPConnection("core", 810, timeout=4)
            try:
                conn.request("GET", path, headers={"Authorization": bearer})
                result = conn.getresponse()
                if result.status != 200:
                    self.send_error(502)
                    return
                raw = result.read(65537)
                if not 1 <= len(raw) <= 65536:
                    self.send_error(502)
                    return
            except (OSError, HTTPException):
                self.send_error(502)
                return
            finally:
                conn.close()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        thread.start()
        try:
            yield server.server_port
        finally:
            server.shutdown()
            thread.join()


def run_measurement(lock, modules, run, token):
    measure, _ = load_measure_only(lock, modules)
    with canonical_core_readback(run, token) as port:
        return measure(port, token, run)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lock", type=Path, required=True)
    parser.add_argument("--modules", type=Path, required=True)
    parser.add_argument("--run", help="new Run from this receiver; defaults to import-only")
    args = parser.parse_args()
    if args.run is None:
        _, receipt = load_measure_only(args.lock, args.modules)
    else:
        require(os.getenv("GITHUB_ACTIONS") == "true"
                and os.getenv("RUNNER_ENVIRONMENT") == "github-hosted"
                and os.getenv("V3_N8N_MEASUREMENT_LAB") == "1"
                and os.getuid() != 0, "disposable receiver only")
        receipt = run_measurement(args.lock, args.modules, args.run, os.getenv("V3_LAB_TOKEN", ""))
    print(json.dumps(receipt, sort_keys=True))


if __name__ == "__main__":
    main()
