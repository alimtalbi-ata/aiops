"""Offline file evidence for the #1162 LAB Owner, before any campaign.

Usage: python verify_enterprise_owner_files.py /path/to/full-receiver-content
Reads the existing OCI store only. The BOM digest is pinned to the independently
checked LAB manifest from run 51841931192. Does not authorize a receiver or
replace signature, whole-archive, runtime or independent acceptance checks.
"""
import argparse
import hashlib
import json
import tarfile
from pathlib import Path, PurePosixPath

from oci_transport import (FULL_ENTERPRISE_PROFILE, LAYERS, MANIFESTS, MAX_BLOB,
                           descriptor, digest, parse, read_bom, require)

SOURCE = "7104eeeae27fbc9dab63fbc1661dbb7972766042"
BOM = "sha256:c7ad37f3ea079951a374a376e2fe0ee0d269eb620c246d7eefec40fb4900234c"
FILES = {
    "lab/source-sha": digest((SOURCE + "\n").encode()),
    "lab/qa/enterprise_proxy_campaign_diagnostics.py":
        "sha256:65db360b58a3e6db67821fb1025da7233e85b1cc0a98491c6a73a0cbaf95d2ea",
    "lab/qa/enterprise_proxy_product_worker_campaign.py":
        "sha256:8d8f4f2f904a03912ad20999e1b58985f7be263b5e0dbc79c9933edf09724057",
    "lab/vertical/dual_model_advisory.py":
        "sha256:c1f55505824bd03c6021c9c164e574e18614cf974281103ca263ae2cdbdf8f4e",
}


def _document(path, expected):
    require(not path.is_symlink() and path.is_file() and path.stat().st_size <= 1024**2,
            "missing or unsafe OCI document")
    raw = path.read_bytes()
    require(digest(raw) == expected, "foreign OCI document")
    return raw


def _scan(layer, found, blob):
    # Conservative proof: require one unique regular copy, even across layers.
    # A whiteout on a required file or an opaque ancestor invalidates the proof.
    ancestors = {parent for name in FILES for parent in PurePosixPath(name).parents}
    protected = ancestors | {PurePosixPath(name) for name in FILES}
    for item in layer:
        path = PurePosixPath(item.name)
        require(not path.is_absolute() and ".." not in path.parts, "invalid layer path")
        if path.name.startswith(".wh."):
            hidden = path.parent / path.name[4:]
            require(hidden not in protected and not
                    (path.name == ".wh..wh..opq" and path.parent in ancestors),
                    "masked Owner path")
        if path in ancestors:
            require(item.isdir(), "non-directory Owner ancestor")
        key = str(path)
        if key in FILES:
            require(key not in found and item.isreg() and not item.issparse()
                    and 0 < item.size <= 1024**2, "ambiguous or unsafe Owner file")
            with layer.extractfile(item) as stream:
                raw = stream.read()
            require(digest(raw) == FILES[key], "Owner file bytes differ")
            found[key] = {"sha256": FILES[key], "layer": blob}


def verify(root):
    root = Path(root)
    require(root.absolute() == root.resolve(strict=True), "indirect content path")
    bom = read_bom(_document(root / "image-bom.json", BOM))
    require(bom["source_sha"] == SOURCE and bom["classification"] == FULL_ENTERPRISE_PROFILE,
            "wrong Owner BOM scope")
    store = root / "blobs"
    require(store.is_dir() and not store.is_symlink(), "unsafe blob store")
    owner = bom["images"]["enterprise-owner"]["manifest_digest"]
    manifest = parse(_document(store / owner[7:], owner))
    require(manifest["mediaType"] in MANIFESTS and manifest["schemaVersion"] == 2
            and 1 <= len(manifest["layers"]) <= 256, "unsupported Owner manifest")
    found = {}
    for entry in manifest["layers"]:
        blob, size = descriptor(entry, LAYERS, MAX_BLOB)
        require(not entry["mediaType"].endswith("+zstd"), "unsupported Owner layer compression")
        path = store / blob[7:]
        require(not path.is_symlink() and path.is_file() and path.stat().st_size == size,
                "missing or unsafe Owner layer")
        with path.open("rb") as stream:
            require("sha256:" + hashlib.file_digest(stream, "sha256").hexdigest() == blob,
                    "Owner layer digest mismatch")
            stream.seek(0)
            with tarfile.open(fileobj=stream, mode="r|*") as layer:
                _scan(layer, found, blob)
    require(found.keys() == FILES.keys(), "incomplete Owner file proof")
    return {"classification": "LAB_OWNER_FILE_BYTES_ONLY", "source_sha": SOURCE,
            "producer_run": 51841931192, "bom_sha256": BOM, "owner_manifest": owner,
            "files": found, "runtime_qualified": False, "production_authorized": False}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("content", type=Path)
    print(json.dumps(verify(parser.parse_args().content), sort_keys=True))
