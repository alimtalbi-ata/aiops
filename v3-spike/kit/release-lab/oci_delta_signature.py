"""Authenticated incremental OCI LAB delivery.

Authentication alone never authorizes installation,
qualification inheritance or production activation.
"""
import json

from distribution_manifest import (
    authenticated_statement,
    canonical,
    read_regular,
    require,
    sha,
    write_new,
)
from oci_transport import read_bom
from oci_partial import compose_partial

CLASSIFICATION = "V3_ENTERPRISE_INCREMENTAL_LAB_DELIVERY"

MAX_BOM = 1024**2
MAX_DELTA = 64 * 1024**2


def statement(base_raw, partial_raw, archive_raw):
    base = read_bom(base_raw)
    compose_partial(base_raw, partial_raw)
    partial = json.loads(partial_raw)

    return {
        "schema_version": 1,
        "classification": CLASSIFICATION,
        "platform": "linux/amd64",
        "base_source_sha": base["source_sha"],
        "target_source_sha": partial["source_sha"],
        "base_bom_sha256": sha(base_raw),
        "partial_bom_sha256": sha(partial_raw),
        "delta_archive_sha256": sha(archive_raw),
        "delta_archive_bytes": len(archive_raw),
        "replaced_roles": sorted(partial["images"]),
        "previous_images": {
            role: base["images"][role]["manifest_digest"]
            for role in sorted(partial["images"])
        },
        "replacement_images": {
            role: partial["images"][role]["manifest_digest"]
            for role in sorted(partial["images"])
        },
        "production_authorized": False,
        "installation_authorized": False,
    }


def create(path, base, partial, archive):
    doc = statement(
        read_regular(base, MAX_BOM),
        read_regular(partial, MAX_BOM),
        read_regular(archive, MAX_DELTA),
    )
    raw = canonical(doc)
    write_new(path, raw)
    return sha(raw)


def verify(
    path, signature, public_key, expected_key_sha,
    base, partial, archive, expected_base_sha,
    expected_target_source,
):
    raw, key_sha = authenticated_statement(
        path, signature, public_key, expected_key_sha
    )

    base_raw = read_regular(base, MAX_BOM)
    partial_raw = read_regular(partial, MAX_BOM)
    archive_raw = read_regular(archive, MAX_DELTA)

    require(
        sha(base_raw) == expected_base_sha,
        "unexpected base BOM",
    )

    expected = statement(
        base_raw, partial_raw, archive_raw
    )

    require(
        expected["target_source_sha"] == expected_target_source,
        "unexpected target source",
    )

    require(
        raw == canonical(expected),
        "noncanonical or mismatched delta statement",
    )

    return {
        "result": "DELTA_SIGNATURE_VERIFIED_ONLY",
        "statement_sha256": sha(raw),
        "public_key_sha256": key_sha,
        "statement": expected,
        "signature_verified": True,
        "base_signature_verified": False,
        "content_verified": False,
        "qualification_verified": False,
        "installation_authorized": False,
        "activated": False,
        "production_authorized": False,
    }


if __name__ == "__main__":
    import sys
    from pathlib import Path

    args = sys.argv[1:]

    if len(args) != 9:
        raise SystemExit(
            "MANIFEST SIG PUBLIC_DER TRUSTED_KEY_SHA "
            "BASE_BOM PARTIAL_BOM ARCHIVE "
            "EXPECTED_BASE_SHA EXPECTED_TARGET_SOURCE"
        )

    receipt = verify(
        Path(args[0]),
        Path(args[1]),
        Path(args[2]),
        args[3],
        Path(args[4]),
        Path(args[5]),
        Path(args[6]),
        args[7],
        args[8],
    )

    print(json.dumps(receipt, indent=2))
