"""Content-addressed OCI delta planning.

Reuses the existing OCI descriptor validator.
No installation, signature or activation authority.
"""
import hashlib
import stat
from pathlib import Path

from oci_transport import (
    read_bom, digest, require, walk,
    valid_digest, MAX_BLOB,
)
from oci_envelope import open_regular
from oci_partial import compose_partial
from oci_composite import canonical


def blob_reader(stores):
    stores = [Path(p) for p in stores]

    for store in stores:
        require(
            store.is_dir() and not store.is_symlink(),
            "unsafe blob store",
        )

    def get(service, kind, value, size):
        require(valid_digest(value), "invalid digest")

        limit = (
            1024**2 if kind == "manifests"
            else 4 * 1024**2 if kind == "config"
            else MAX_BLOB
        )

        for store in stores:
            path = store / value[7:]

            if not path.exists() and not path.is_symlink():
                continue

            with open_regular(path) as f:
                import os
                info = os.fstat(f.fileno())
                length = info.st_size

                require(
                    stat.S_ISREG(info.st_mode)
                    and 0 < length <= limit
                    and (size is None or size == length),
                    "invalid blob size",
                )

                if kind == "blobs":
                    actual = (
                        "sha256:"
                        + hashlib.file_digest(
                            f, "sha256"
                        ).hexdigest()
                    )
                    data = None
                else:
                    data = f.read(limit + 1)
                    require(
                        len(data) == length,
                        "blob changed while reading",
                    )
                    actual = digest(data)

                require(
                    actual == value,
                    "blob digest mismatch",
                )

                return data, length

        raise ValueError("missing blob: " + value)

    return get


def delta_plan(
    base_raw, partial_raw,
    base_store, candidate_store,
):
    base = read_bom(base_raw)

    composite = compose_partial(
        base_raw, partial_raw
    )

    target = dict(
        base,
        source_sha=composite["target_source_sha"],
        images=composite["images"],
    )

    target = read_bom(canonical(target))

    original = walk(
        base, blob_reader([base_store])
    )

    desired = walk(
        target,
        blob_reader([base_store, candidate_store]),
    )

    reused = sorted(set(original) & set(desired))
    added = sorted(set(desired) - set(original))
    retained = sorted(set(original) - set(desired))

    for d in reused:
        require(
            original[d] == desired[d],
            "inconsistent shared blob size",
        )

    return {
        "schema_version": 1,
        "classification": "V3_OCI_DELTA_PLAN",
        "base_bom_sha256": digest(base_raw),
        "partial_bom_sha256": digest(partial_raw),
        "composite_sha256": digest(
            canonical(composite)
        ),
        "reused_blobs": {
            d: desired[d] for d in reused
        },
        "transfer_blobs": {
            d: desired[d] for d in added
        },
        "rollback_retained_blobs": {
            d: original[d] for d in retained
        },
        "base_blob_count": len(original),
        "target_blob_count": len(desired),
        "transfer_blob_count": len(added),
        "reused_blob_count": len(reused),
        "transfer_bytes": sum(
            desired[d] for d in added
        ),
        "target_bytes": sum(desired.values()),
        "reused_bytes": sum(
            desired[d] for d in reused
        ),
        "content_verified": True,
        "signature_verified": False,
        "qualification_verified": False,
        "installation_authorized": False,
        "activated": False,
        "production_authorized": False,
    }
