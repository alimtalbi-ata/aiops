"""Optional OCI Demo local immutable observed-packet archive.

This is not Enterprise Evidence ingestion or authenticated GAMMA readback.
The caller supplies a private, pre-provisioned directory; no network or Core writes.
"""
import hashlib
import json
import os
import stat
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
    # Keep incomplete writes for explicit reconciliation; never silently retry.
    # Pin a private directory descriptor and reject symlink traversal.
    directory_fd = os.open(root, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0)
                           | getattr(os, "O_NOFOLLOW", 0))
    try:
        if os.fstat(directory_fd).st_mode & 0o077:
            raise ValueError("archive directory must not be group/world accessible")
        fd = os.open(name, os.O_CREAT | os.O_EXCL | os.O_WRONLY
                     | getattr(os, "O_NOFOLLOW", 0), 0o600, dir_fd=directory_fd)
        with os.fdopen(fd, "wb") as stream:
            stream.write(body)
            stream.flush()
            os.fsync(stream.fileno())
        os.fsync(directory_fd)
        read_fd = os.open(name, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0),
                          dir_fd=directory_fd)
        with os.fdopen(read_fd, "rb") as stream:
            persisted = stream.read(len(body) + 1)
        if persisted != body:
            raise ValueError("archive readback mismatch")
        result = verify_observed_readback_against_play(
            receipt, scenario_id, json.loads(persisted)["evidence_requests"])
    finally:
        os.close(directory_fd)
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

def main():
    """Explicit local archive operation; never implicitly invoked by play."""
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--receipt-file", required=True)
    parser.add_argument("--scenario", required=True)
    parser.add_argument("--private-directory", required=True)
    args = parser.parse_args()
    source = Path(args.receipt_file)
    # Pin and validate the opened inode, not a path checked before open.
    # This rejects symlinks, FIFOs/devices and symlink-swap races.
    fd = os.open(source, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
                 | getattr(os, "O_NONBLOCK", 0))
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size > 393216:
            raise ValueError("invalid or oversized play receipt file")
        raw = stream.read(393217)
    if len(raw) > 393216:
        raise ValueError("oversized play receipt file")
    receipt = json.loads(raw)
    result = archive_play(receipt, args.scenario, args.private_directory)
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
