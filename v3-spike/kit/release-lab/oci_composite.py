"""Incremental Enterprise composition candidate.

Preserves original image identities and per-image provenance.
Does not authorize installation or inherit qualification.
"""
import json
from copy import deepcopy

from oci_transport import (
    read_bom,
    digest,
    require,
    FULL_ENTERPRISE_PROFILE,
)


def canonical(value):
    return json.dumps(
        value, sort_keys=True, separators=(",", ":")
    ).encode()


def compose(base_raw, candidate_raw, replacements):
    base = read_bom(base_raw)
    candidate = read_bom(candidate_raw)

    require(
        base["classification"]
        == candidate["classification"]
        == FULL_ENTERPRISE_PROFILE,
        "Enterprise inventories required",
    )

    require(
        isinstance(replacements, (list, tuple))
        and all(type(r) is str for r in replacements),
        "invalid replacement list",
    )

    selected = set(replacements)

    require(
        len(selected) == len(replacements),
        "duplicate replacement",
    )

    require(
        selected <= set(base["images"]),
        "unknown replacement role",
    )

    require(bool(selected), "empty update")

    images = {}
    provenance = {}
    changes = []

    base_digest = digest(base_raw)
    candidate_digest = digest(candidate_raw)

    for role in sorted(base["images"]):
        old = base["images"][role]

        if role in selected:
            new = candidate["images"][role]

            require(
                old["manifest_digest"]
                != new["manifest_digest"],
                "replacement must change image digest",
            )

            images[role] = deepcopy(new)

            provenance[role] = {
                "origin": "CANDIDATE",
                "source_sha": candidate["source_sha"],
                "origin_bom_sha256": candidate_digest,
                "qualification": "REQUIRED",
            }

            changes.append({
                "role": role,
                "previous": old["manifest_digest"],
                "candidate": new["manifest_digest"],
            })
        else:
            images[role] = deepcopy(old)

            provenance[role] = {
                "origin": "BASE",
                "source_sha": base["source_sha"],
                "origin_bom_sha256": base_digest,
                "qualification": "INHERITANCE_UNVERIFIED",
            }

    return {
        "schema_version": 1,
        "classification": "V3_OCI_COMPOSITE_CANDIDATE",
        "base_bom_sha256": base_digest,
        "candidate_bom_sha256": candidate_digest,
        "target_source_sha": candidate["source_sha"],
        "images": images,
        "provenance": provenance,
        "changes": changes,
        "reused_count": len(images) - len(selected),
        "replaced_count": len(selected),
        "signature_verified": False,
        "qualification_verified": False,
        "installation_authorized": False,
        "activated": False,
        "production_authorized": False,
    }
