"""Joint authentication of an Enterprise base BOM and LAB delta.

No installation authority or qualification inheritance.
"""
from pathlib import Path
from tempfile import TemporaryDirectory

from distribution_manifest import (
    verify as verify_base,
    FULL_ENTERPRISE_CLASSIFICATION,
    read_regular,
    require,
    sha,
    write_new,
)
from oci_delta_signature import (
    verify as verify_delta,
    MAX_BOM,
    MAX_DELTA,
)
from oci_delta_envelope import verify_content


def admit(
    *,
    base_manifest,
    base_signature,
    base_public,
    base_trust,
    base_source,
    base_daemon,
    expected_base_sha,
    delta_manifest,
    delta_signature,
    delta_public,
    delta_trust,
    target_source,
    base_bom,
    partial_bom,
    archive,
    base_store,
):
    base_raw = read_regular(base_bom, MAX_BOM)
    partial_raw = read_regular(partial_bom, MAX_BOM)
    archive_raw = read_regular(archive, MAX_DELTA)

    base_auth = verify_base(
        base_manifest,
        base_signature,
        base_public,
        base_trust,
        base_source,
        base_daemon,
        classification=FULL_ENTERPRISE_CLASSIFICATION,
    )

    require(
        base_auth["statement"]["bom_sha256"]
        == expected_base_sha
        == sha(base_raw),
        "base BOM not bound to trusted distribution",
    )

    # Private copies bind authentication and content
    # verification to the exact same input bytes.
    with TemporaryDirectory(prefix="e34-admission-") as tmp:
        root = Path(tmp)

        for name, data in (
            ("base.json", base_raw),
            ("partial.json", partial_raw),
            ("delta.tar.gz", archive_raw),
        ):
            write_new(root / name, data)

        delta_auth = verify_delta(
            delta_manifest,
            delta_signature,
            delta_public,
            delta_trust,
            root / "base.json",
            root / "partial.json",
            root / "delta.tar.gz",
            expected_base_sha,
            target_source,
        )

        statement = delta_auth["statement"]

        require(
            statement["base_source_sha"] == base_source,
            "base source mismatch",
        )

        content = verify_content(
            base_raw,
            partial_raw,
            archive_raw,
            statement["delta_archive_sha256"],
            base_store,
        )

        require(
            content["replaced_roles"]
            == statement["replaced_roles"],
            "replacement scope mismatch",
        )

    return {
        **content,
        "result": "AUTHENTICATED_DELTA_CONTENT_ONLY",
        "base_signature_verified": True,
        "base_bom_authenticated": True,
        "base_distribution_fully_verified": False,
        "signature_verified": True,
        "base_statement_sha256":
            base_auth["statement_sha256"],
        "delta_statement_sha256":
            delta_auth["statement_sha256"],
        "base_public_key_sha256":
            base_auth["public_key_sha256"],
        "delta_public_key_sha256":
            delta_auth["public_key_sha256"],
        "target_source_sha": target_source,
        "qualification_verified": False,
        "qualification_inherited": False,
        "installation_authorized": False,
        "activated": False,
        "production_authorized": False,
    }
