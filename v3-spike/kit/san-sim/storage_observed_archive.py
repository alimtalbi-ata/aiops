"""Optional OCI Demo local immutable observed-packet archive.

This is not Enterprise Evidence ingestion or authenticated GAMMA readback.
The caller supplies a private, pre-provisioned directory; no network or Core writes.
"""
import hashlib
import json
import os
from pathlib import Path

from storage_play_publication import prepare_observed_evidence_handoff, verify_observed_readback_against_play


def _bytes(document):
    return json.dumps(document, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def archive_play(receipt, scenario_id, directory):
    """Persist validated complete play once, without overwrite or implicit retry."""
    handoff = prepare_observed_evidence_handoff(receipt, scenario_id)
    root = Path(directory)
    if not root.is_dir() or root.is_symlink():
        raise ValueError("pre-provisioned private archive directory required")
    if root.stat().st_mode & 0o077:
        raise ValueError("archive directory must not be group/world accessible")
    digest = handoff["play_receipt_sha256"]
    name = "observed-" + digest + ".json"
    target = root / name
    body = _bytes(handoff)
    if len(body) > 3 * 131072:
        raise ValueError("observed handoff exceeds archive bound")
    fd = os.open(target, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(body)
            stream.flush()
            os.fsync(stream.fileno())
    except BaseException:
        target.unlink(missing_ok=True)
        raise
    # Read actual bytes back; do not rely on in-memory handoff echo.
    persisted = target.read_bytes()
    if persisted != body:
        raise ValueError("archive readback mismatch")
    result = verify_observed_readback_against_play(
        receipt, scenario_id, json.loads(persisted)["evidence_requests"])
    return {
        "schema": "aiops.demo.storage-observed-local-archive.v1",
        "classification": "SYNTHETIC_LAB_LOCAL_ARCHIVE_ONLY",
        "file": name,
        "archive_sha256": hashlib.sha256(persisted).hexdigest(),
        "play_receipt_sha256": digest,
        "matched_count": result["matched_count"],
        "local_readback_verified": True,
        "enterprise_publication_performed": False,
        "authenticated_server_readback_qualified": False,
        "gamma_readback_qualified": False,
        "production_authorized": False,
    }
