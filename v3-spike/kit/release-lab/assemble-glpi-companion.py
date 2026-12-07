"""Assemble the isolated GLPI LAB companion for one verified technical bundle.

The caller verifies OCI transport and signature before using this assembler.
This command never calls Docker, starts services, seeds credentials or changes the base.
"""
import hashlib
import json
from pathlib import Path
import shutil
import sys

KIT = Path(__file__).resolve().parents[1]
BASE_MANIFEST = "0cda5c58ca7deed8ad7559caa9a076991337672ad6f0d78f6dba73bf4faad6e6"
COMPOSE_SOURCE = "0e55a957fca2fee2abb2e1701f0c8f6e9499634ac27127b8806b92abb48f96ff"
BASE_BOM = "99e4105178ac747149bdbaf6e15523e2f001b9b1518149980dc071eac2717b96"
LOCK = {
    "glpi": "glpi/glpi@sha256:6bebc8758e2b8dbc1d9d197378ac8b89c2f312ca064f3b28df9d2b3842865900",
    "db": "mariadb@sha256:aed943ea1f5904cc600bc1459fb25fe09b1a4cf76b6c1ef9a65af57a8b9f1738",
}

def require(condition, reason):
    if not condition:
        raise ValueError(reason)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def read(path):
    require(not path.is_symlink() and path.is_file()
            and path.stat().st_size <= 16 * 1024 * 1024, "expected bounded regular file")
    return path.read_bytes()

def check_base(base):
    manifest_name = "console-distribution-manifest.json"
    manifest_bytes = read(base / manifest_name)
    require(sha(manifest_bytes) == BASE_MANIFEST, "wrong technical base manifest")
    manifest = json.loads(manifest_bytes)
    actual = {}
    for path in base.rglob("*"):
        require(not path.is_symlink(), "symlink in technical base")
        if not path.is_dir() and path != base / manifest_name:
            actual[path.relative_to(base).as_posix()] = sha(read(path))
    require(actual == manifest["files"], "technical base file closure mismatch")
    require(actual["enterprise-console-bom.json"] == BASE_BOM, "wrong technical base BOM")

def pinned_compose(source):
    raw = read(source)
    require(sha(raw) == COMPOSE_SOURCE, "unexpected GLPI Compose source")
    text = raw.decode("utf-8")
    for marker, service in (
            (LOCK["db"], "db"),
            ('${GLPI_LAB_IMAGE:?explicit tested image required}', "glpi")):
        old = f"    image: {marker}\n"
        require(text.count(old) == 1, "unexpected image declaration")
        text = text.replace(old, f"    image: {LOCK[service]}\n    pull_policy: never\n")
    return text.encode("utf-8")

def assemble(base, out):
    require(base.is_dir() and not base.is_symlink(), "expected technical base directory")
    base = base.resolve(strict=True)
    require(not out.exists() and not out.is_symlink() and out.parent.is_dir(), "expected new output")
    out = out.resolve()
    require(base != out and base not in out.parents, "output cannot be inside the base")
    check_base(base)
    compose = pinned_compose(KIT / "glpi-native.compose.yml")
    receipt = {
        "classification": "V3_GLPI_COMPANION_ASSEMBLED_ONLY",
        "platform": "linux/amd64",
        "technical_base_manifest_sha256": BASE_MANIFEST,
        "technical_base_bom_sha256": BASE_BOM,
        "technical_base_receiver_run": 47854238113,
        "source_compose_sha256": COMPOSE_SOURCE,
        "image_evidence": {"run": 47396592662, "artifact": 15876830340},
        "images": LOCK,
        "files": {"compose.glpi.yml": sha(compose)},
        "requires_preloaded_exact_images": True,
        "runtime_qualified": False,
        "production_authorized": False,
    }
    out.mkdir(mode=0o700)
    try:
        (out / "compose.glpi.yml").write_bytes(compose)
        (out / "glpi-companion.json").write_text(json.dumps(receipt, sort_keys=True, indent=2) + "\n")
    except OSError:
        shutil.rmtree(out)
        raise
    return receipt

if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("assemble-glpi-companion.py VERIFIED_TECHNICAL_BUNDLE NEW_COMPANION_DIR")
    try:
        print(json.dumps(assemble(Path(sys.argv[1]), Path(sys.argv[2])), sort_keys=True))
    except (OSError, ValueError) as exc:
        raise SystemExit(f"GLPI companion refused: {exc}") from exc
