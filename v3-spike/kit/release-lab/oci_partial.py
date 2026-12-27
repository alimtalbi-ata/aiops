"""Compose an Enterprise candidate from a partial inventory.

No signature, qualification or installation authority.
"""
import re
from copy import deepcopy

from oci_transport import (
    parse, read_bom, digest, require,
    FULL_ENTERPRISE_PROFILE,
)
from oci_composite import compose, canonical


PARTIAL_PROFILE = "V3_OCI_PARTIAL_IMAGE_BOM"

FIELDS = {
    "schema_version",
    "classification",
    "base_bom_sha256",
    "source_sha",
    "images",
    "production_authorized",
}


def compose_partial(base_raw, partial_raw):
    base = read_bom(base_raw)

    require(
        base["classification"] == FULL_ENTERPRISE_PROFILE,
        "Enterprise base required",
    )

    require(
        0 < len(partial_raw) <= 1024**2,
        "invalid partial inventory size",
    )

    partial = parse(partial_raw)

    require(
        isinstance(partial, dict)
        and set(partial) == FIELDS,
        "invalid partial inventory fields",
    )

    require(
        type(partial["schema_version"]) is int
        and partial["schema_version"] == 1,
        "invalid schema version",
    )

    require(
        partial["classification"] == PARTIAL_PROFILE,
        "invalid partial profile",
    )

    require(
        partial["production_authorized"] is False,
        "production authority forbidden",
    )

    require(
        partial["base_bom_sha256"] == digest(base_raw),
        "partial inventory bound to another base",
    )

    source = partial["source_sha"]

    require(
        isinstance(source, str)
        and re.fullmatch(r"[a-f0-9]{40}", source),
        "invalid source revision",
    )

    images = partial["images"]

    require(
        isinstance(images, dict)
        and bool(images)
        and set(images) <= set(base["images"]),
        "invalid partial image roles",
    )

    # Reuse the existing strict full inventory validator.
    candidate = deepcopy(base)
    candidate["source_sha"] = source
    candidate["images"].update(deepcopy(images))

    candidate_raw = canonical(candidate)
    read_bom(candidate_raw)

    result = compose(
        base_raw, candidate_raw, sorted(images)
    )

    # The real origin is the partial inventory,
    # not the synthesized validation document.
    partial_digest = digest(partial_raw)

    result.pop("candidate_bom_sha256")
    result["partial_bom_sha256"] = partial_digest
    result["classification"] = (
        "V3_OCI_PARTIAL_COMPOSITE_CANDIDATE"
    )

    for role in images:
        result["provenance"][role].update({
            "origin": "PARTIAL_CANDIDATE",
            "origin_bom_sha256": partial_digest,
        })

    return result
