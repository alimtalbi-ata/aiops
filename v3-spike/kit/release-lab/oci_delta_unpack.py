"""Offline reconstruction; expected digests must be authenticated by caller."""
import os
import shutil
import tarfile
import tempfile
from pathlib import Path
from oci_transport import (verify, require, digest, valid_digest, parse, read_bom,
                           FULL_ENTERPRISE_PROFILE)
from oci_envelope import open_regular, sha_file, member_identity, MAX_ARCHIVE, MAX_MEMBERS, MAX_TOTAL, HashedReader
from oci_delta_inventory import inventory

def require_full_profile(root, expected_sha):
    raw = (root / "image-bom.json").read_bytes()
    require(digest(raw) == expected_sha, "BOM digest mismatch")
    require(read_bom(raw)["classification"] == FULL_ENTERPRISE_PROFILE,
            "signed delta requires FULL Enterprise")


def reconstruct(baseline, archive, destination, baseline_sha, target_sha, archive_sha, *,
                expected_delta_sha=None, expected_full_source=None):
    require(expected_delta_sha is None or valid_digest(expected_delta_sha), "invalid inventory digest")
    verify(baseline, baseline_sha)
    if expected_full_source is not None:
        require_full_profile(baseline, baseline_sha)
    require(valid_digest(target_sha) and valid_digest(archive_sha), "expected digests required")
    require(not destination.exists() and not destination.is_symlink(), "destination exists")
    with tempfile.TemporaryDirectory(prefix=".delta-stage-", dir=destination.parent) as tmp:
        stage = Path(tmp) / "content"
        stage.mkdir(mode=0o700)
        (stage / "blobs").mkdir(mode=0o700)
        with open_regular(archive) as f:
            require(0 < os.fstat(f.fileno()).st_size <= MAX_ARCHIVE, "archive size")
            require(sha_file(f) == archive_sha, "archive digest mismatch")
            with tarfile.open(fileobj=f, mode="r:") as tar:
                seen = set()
                total = 0
                for m in tar:
                    require(m.type == tarfile.REGTYPE and not m.pax_headers and not m.sparse and not m.linkname, "invalid member")
                    require(m.name not in seen and len(seen) < MAX_MEMBERS + 1, "duplicate or excessive members")
                    if not seen:
                        require(m.name == "delta.json" and 0 < m.size <= 2*1024**2, "invalid inventory")
                        raw = tar.extractfile(m).read()
                        require(expected_delta_sha is None or digest(raw) == expected_delta_sha, "inventory digest mismatch")
                        delta = parse(raw)
                        require(delta["baseline_bom_sha256"] == baseline_sha and delta["target_bom_sha256"] == target_sha, "delta identity mismatch")
                    else:
                        expected, limit = member_identity(m.name, target_sha)
                        require(0 < m.size <= limit, "member size")
                        total += m.size
                        require(total <= MAX_TOTAL + 1024**2, "total size")
                        with tar.extractfile(m) as stream, (stage / m.name).open("xb") as out:
                            reader = HashedReader(stream)
                            shutil.copyfileobj(reader, out, 1024**2)
                            require(reader.digest() == expected, "member digest mismatch")
                    seen.add(m.name)
                require("delta.json" in seen and "image-bom.json" in seen, "missing metadata")
            require(sha_file(f) == archive_sha, "archive changed")
        reused = delta["reused_blobs"]
        require(isinstance(reused, list) and len(reused) <= MAX_MEMBERS and all(valid_digest(d) for d in reused), "invalid reuse inventory")
        for d in reused:
            with open_regular(baseline / "blobs" / d[7:]) as src, (stage / "blobs" / d[7:]).open("xb") as out:
                shutil.copyfileobj(src, out, 1024**2)
        report = verify(stage, target_sha)
        if expected_full_source is not None:
            require_full_profile(stage, target_sha)
            require(report["source_sha"] == expected_full_source, "target source mismatch")
        require(inventory(baseline, stage, baseline_sha, target_sha) == delta, "inventory mismatch")
        require(not destination.exists() and not destination.is_symlink(), "destination exists")
        for p in [*(stage / "blobs").iterdir(), stage / "image-bom.json", stage / "blobs", stage]:
            fd = os.open(p, os.O_RDONLY)
            try: os.fsync(fd)
            finally: os.close(fd)
        os.rename(stage, destination)
        fd = os.open(destination.parent, os.O_RDONLY)
        try: os.fsync(fd)
        finally: os.close(fd)
        return {**report, "archive_sha256": archive_sha, "activated": False, "signature_verified": False}


def reconstruct_signed(baseline, archive, destination, statement_path, signature, public_key,
                       expected_key_sha, source, daemon, baseline_sha, target_sha,
                       archive_sha, delta_sha, target_statement_sha):
    """Authenticate delta before reconstruction; full target support admission remains separate."""
    from oci_delta_signature import verify as verify_signature
    receipt = verify_signature(statement_path, signature, public_key, expected_key_sha,
                               source, daemon, baseline_sha, target_sha, archive_sha,
                               delta_sha, target_statement_sha)
    report = reconstruct(baseline, archive, destination, baseline_sha, target_sha,
                         archive_sha, expected_delta_sha=delta_sha,
                         expected_full_source=receipt["statement"]["source_sha"])
    return {**report, "signature_verified": True,
            "delta_statement_sha256": receipt["statement_sha256"],
            "target_statement_sha256": target_statement_sha,
            "target_support_admitted": False, "production_authorized": False}
