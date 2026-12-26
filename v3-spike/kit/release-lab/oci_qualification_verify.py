"""Verify signed, component-scoped LAB qualification."""

from distribution_manifest import (
    authenticated_statement,
    canonical,
    read_regular,
    require,
    sha,
)
from oci_transport import parse


def verify_qualification(
    receipt_path,
    signature_path,
    public_key,
    trusted_key_sha,
    log_path,
    admission,
    candidate_digest,
):
    raw, key_sha = authenticated_statement(
        receipt_path,
        signature_path,
        public_key,
        trusted_key_sha,
    )

    r = parse(raw)

    require(raw == canonical(r), "noncanonical receipt")

    require(
        r["result"] ==
        "TARGETED_BROWSER_FIXTURE_QUALIFICATION_PASS",
        "unsupported qualification",
    )

    require(
        admission["result"] ==
        "AUTHENTICATED_DELTA_CONTENT_ONLY",
        "fresh admission required",
    )

    require(
        r["component"] == "enterprise-browser"
        and r["replaced_roles"] == ["enterprise-browser"]
        and admission["replaced_roles"] == ["enterprise-browser"],
        "invalid component scope",
    )

    for field in (
        "base_bom_sha256",
        "partial_bom_sha256",
        "archive_sha256",
        "base_statement_sha256",
        "delta_statement_sha256",
        "base_public_key_sha256",
        "delta_public_key_sha256",
        "target_source_sha",
    ):
        require(
            r[field] == admission[field],
            "qualification binding mismatch: " + field,
        )

    require(
        r["candidate_digest"] == candidate_digest
        and r["engine_image_id"] == candidate_digest,
        "candidate identity mismatch",
    )

    require(
        r["registry_reference"] ==
        "127.0.0.1:15083/aiops-v3/enterprise-browser@"
        + candidate_digest,
        "unexpected registry reference",
    )

    require(
        r["test_suite"] ==
        "test_enterprise_proxy_gamma_browser.py",
        "unexpected test suite",
    )

    for field in (
        "signature_verified",
        "base_signature_verified",
        "content_verified",
        "component_fixture_qualification_verified",
    ):
        require(r[field] is True, "missing proof: " + field)

    for field in (
        "historical_product_replay_verified",
        "qualification_inherited",
        "qualification_verified",
        "installation_authorized",
        "activated",
        "production_authorized",
    ):
        require(r[field] is False, "invalid authority: " + field)

    require(
        type(r["services_restarted"]) is int
        and r["services_restarted"] == 0,
        "unexpected service restart",
    )

    log = read_regular(log_path, 1024**2)

    require(
        sha(log) == r["test_log_sha256"],
        "qualification log mismatch",
    )

    require(
        key_sha == admission["delta_public_key_sha256"],
        "unexpected qualification signer",
    )

    return {
        "result": "SIGNED_COMPONENT_QUALIFICATION_VERIFIED",
        "component": "enterprise-browser",
        "candidate_digest": candidate_digest,
        "qualification_receipt_sha256": sha(raw),
        "qualification_public_key_sha256": key_sha,
        "component_fixture_qualification_verified": True,
        "installation_authorized": False,
        "production_authorized": False,
        "activated": False,
    }
