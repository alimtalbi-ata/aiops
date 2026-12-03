"""Verify the digest-pinned E17 LAB image inventory and recursive import origins."""
import ast
import hashlib
import importlib
import json
import os
from pathlib import Path
import sys


def require(ok, message):
    if not ok:
        raise ValueError(message)


def verify(root, report):
    root = root.resolve(strict=True)
    vertical = root / "vertical"
    expected = {k: v for k, v in report["files"].items() if k.endswith(".py")}
    files = {f.relative_to(root).as_posix(): f for f in root.rglob("*.py")}
    require(bool(expected) and set(files) == set(expected), "image Python inventory mismatch")
    for name, f in files.items():
        require(f.is_file() and not f.is_symlink() and f.resolve() == f,
                "linked or nonregular Python file: " + name)
        raw = f.read_bytes()
        require(hashlib.sha256(raw).hexdigest() == expected[name], "image Python digest mismatch: " + name)
        ast.parse(raw, filename=name)
    modules = {}
    for name in sorted(expected):
        if not name.startswith("vertical/"):
            continue
        parts = Path(name).relative_to("vertical").with_suffix("").parts
        require(all(part.isidentifier() for part in parts), "invalid module path: " + name)
        # A reviewed package __init__.py is imported as the package itself.
        module = ".".join(parts[:-1] if parts[-1] == "__init__" else parts)
        require(bool(module) and module not in modules, "duplicate or empty module identity: " + name)
        modules[module] = files[name]
    require(bool(modules), "empty vertical module inventory")
    # Reject an already loaded foreign module before importing any dependants.
    for name, path in modules.items():
        if name in sys.modules:
            origin = getattr(sys.modules[name], "__file__", None)
            require(origin is not None and Path(origin).resolve(strict=True) == path,
                    "unexpected module origin: " + name)
    sys.path.insert(0, str(vertical))
    try:
        for name, path in modules.items():
            obj = importlib.import_module(name)
            origin = getattr(obj, "__file__", None)
            require(origin is not None and Path(origin).resolve(strict=True) == path,
                    "unexpected module origin: " + name)
    finally:
        sys.path.remove(str(vertical))
    return len(modules)


if __name__ == "__main__":
    require(os.getuid() == 1000, "unexpected image user")
    verify(Path("/lab"), json.load(sys.stdin))
    import temporalio
    print("E17_TARGET_IMAGE_MANIFEST_AND_IMPORTS_PASS")
