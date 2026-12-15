"""Separate v4 signature scope for future mixed-provenance LAB distributions.

Never accepted by the v3 verifier. This module binds identity and provenance;
content, SBOM, runtime and provenance verification remain separate admission gates.
"""
from distribution_manifest import (
    FULL_ENTERPRISE_CLASSIFICATION, DIGEST, SOURCE, canonical, require,
    statement as original_statement, authenticated_statement, sha,
)

CLASSIFICATION = "V3_FULL_ENTERPRISE_MIXED_PROVENANCE_LAB_DISTRIBUTION"
FIELDS = (
    "assembly_source_sha", "baseline_source_sha", "gamma_build_source_sha",
    "baseline_statement_sha256", "baseline_bom_sha256",
    "inventory_proposal_sha256", "provenance_index_sha256",
    "gamma_identity_receipt_sha256", "gamma_spdx_artifact_sha256",
    "bom_sha256", "archive_sha256", "support_manifest_sha256",
    "support_verifier_sha256", "sbom_index_sha256",
    "registry_reference", "assembly_daemon_id",
)
BASELINE = "b35854e1bca2193b76a65e4ad06cbcb92ab09750"
BASELINE_STATEMENT = "sha256:da9dce15e5c7348b294864683abb0c397f5325d02d79cc0affdb6b8fcbbe4491"
BASELINE_BOM = "sha256:07f7a914e1bb41b27e3b2c16943442051843580b621a5ab678dc199b5d2f8369"
GAMMA = "17945a99a7ddc0156db3141740e4c6c69f295265"
PROPOSAL = "sha256:bc98fa236c3effb71245e4063aa525d34ff1fb7ba5e56711cd996339879df3e7"
PROVENANCE = "sha256:08eda5f260e8ba248d79d149bef205f6b4d0568f7ac3efe3d95710b1c62a14a7"
IDENTITY = "sha256:15d29d203ba27b9f53ef0325dc0785f0cd97a0c918aecd7dab661d2df4fa3e57"
SPDX = "sha256:0979daf022d3212d920e267d523081ecd73fc6fe27434fec23ad84031848761b"


def statement(fields):
    require(type(fields) is dict and set(fields) == set(FIELDS),
            "unexpected or missing mixed provenance fields")
    for k in ("assembly_source_sha", "baseline_source_sha", "gamma_build_source_sha"):
        require(isinstance(fields[k], str) and SOURCE.fullmatch(fields[k]), "invalid source")
    for k in (x for x in FIELDS if x.endswith("_sha256")):
        require(isinstance(fields[k], str) and DIGEST.fullmatch(fields[k]), "invalid digest")
    pins = dict(baseline_source_sha=BASELINE, baseline_statement_sha256=BASELINE_STATEMENT,
                baseline_bom_sha256=BASELINE_BOM, gamma_build_source_sha=GAMMA,
                inventory_proposal_sha256=PROPOSAL, provenance_index_sha256=PROVENANCE,
                gamma_identity_receipt_sha256=IDENTITY, gamma_spdx_artifact_sha256=SPDX)
    require(all(fields[k] == v for k,v in pins.items()), "foreign provenance")
    require(fields["assembly_source_sha"] not in (BASELINE, GAMMA), "distinct assembly source required")
    require(fields["bom_sha256"] != BASELINE_BOM, "baseline BOM cannot be relabelled")
    original_statement(fields["assembly_source_sha"], fields["bom_sha256"],
                       fields["archive_sha256"], fields["support_manifest_sha256"],
                       fields["support_verifier_sha256"], fields["sbom_index_sha256"],
                       fields["registry_reference"], fields["assembly_daemon_id"],
                       classification=FULL_ENTERPRISE_CLASSIFICATION)
    return dict(schema_version=4, classification=CLASSIFICATION,
                **fields, platform="linux/amd64", provenance_mode="MIXED_GAMMA_ONLY",
                reused_roles=23, replaced_roles=["gamma"], production_authorized=False)


def verify(path, signature, public_key, expected_key_sha, expected_fields):
    """Expected fields must come from independently admitted content, not the signature."""
    expected = statement(expected_fields)
    raw, key_sha = authenticated_statement(path, signature, public_key, expected_key_sha)
    require(raw == canonical(expected), "noncanonical statement or wrong mixed provenance scope")
    return dict(classification=CLASSIFICATION, result="SIGNATURE_SCOPE_VERIFIED",
                statement_sha256=sha(raw), public_key_sha256=key_sha,
                statement=expected, content_verified=False, provenance_verified=False,
                runtime_qualified=False, distribution_authorized=False,
                production_authorized=False, enterprise_l4="HOLD")
