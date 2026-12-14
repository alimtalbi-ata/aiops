"""Verify the exact LAB measurement import closure; no network or Core access."""
import argparse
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lock", type=Path, required=True)
    parser.add_argument("--modules", type=Path, required=True)
    args = parser.parse_args()
    _, receipt = load_measure_only(args.lock, args.modules)
    print(json.dumps(receipt, sort_keys=True))


if __name__ == "__main__":
    main()
