#!/usr/bin/env python3
"""Verify a Storage LAB support directory and its original Docker image archive."""
import argparse
import hashlib
import json
import pathlib
import re
import subprocess

FILES = {
    "kit/release-lab/storage-companion-import.py",
    "kit/release-lab/storage-companion-compose.py",
    "kit/release-lab/storage-companion-enable.py",
    "kit/release-lab/storage-companion-seal.py",
    "kit/san-sim/compose.yml",
    "kit/san-sim/compose.mock.yml",
    "kit/san-sim/compose.observer.yml",
    "kit/nas-wire-lab/compose.yml",
    "kit/nas-wire-lab/compose.capacity.yml",
}

def digest(path):
    if not path.is_file() or path.is_symlink():
        raise ValueError("regular file required: " + str(path))
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()

def verify(support, archive, trusted_key_sha256):
    if not re.fullmatch(r"[a-f0-9]{64}", trusted_key_sha256):
        raise ValueError("explicit trusted public key fingerprint required")
    if support.resolve() != support.absolute() or archive.resolve() != archive.absolute():
        raise ValueError("real support and archive paths required")
    pub = support / "public.pem"
    statement = support / "storage-seal.json"
    signature = support / "storage-seal.sig"
    if digest(pub) != trusted_key_sha256:
        raise ValueError("untrusted public key")
    digest(statement)
    digest(signature)
    subprocess.run(["openssl", "pkeyutl", "-verify", "-pubin", "-inkey", str(pub),
                    "-rawin", "-in", str(statement), "-sigfile", str(signature)], check=True)
    data = json.loads(statement.read_text())
    if (data["classification"] != "STORAGE_LAB_EPHEMERAL_ED25519_SUPPORT_V1"
            or data["production_authorized"] is not False
            or data["archive_source"] != "16c2ab56a81f48a77866c1433eee5c65a4100982"
            or data["archive_manifest_sha256"] != "df16d03914c0d04aea813da668d73761aa5d28c609f275132b5b5aca9ef486cf"
            or not re.fullmatch(r"[a-f0-9]{40}", data["support_source"])
            or set(data["files"]) != FILES):
        raise ValueError("unexpected signed scope")
    for name in FILES:
        path = support / name
        if path.resolve() != path.absolute() or digest(path) != data["files"][name]:
            raise ValueError("support file mismatch: " + name)
    if digest(archive / "manifest.json") != data["archive_manifest_sha256"]:
        raise ValueError("archive manifest mismatch")
    if digest(archive / "storage-images.tar") != data["archive_sha256"]:
        raise ValueError("image archive mismatch")
    return {"classification": data["classification"], "support_source": data["support_source"],
            "files_verified": len(FILES), "signature_verified": True,
            "trusted_key_sha256": trusted_key_sha256, "production_authorized": False,
            "services_started": False}

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("support", type=pathlib.Path)
    p.add_argument("archive", type=pathlib.Path)
    p.add_argument("--trusted-key-sha256", required=True)
    args = p.parse_args()
    print(json.dumps(verify(args.support, args.archive, args.trusted_key_sha256), sort_keys=True))
