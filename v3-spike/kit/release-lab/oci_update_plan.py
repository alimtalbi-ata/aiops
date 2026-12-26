"""Read-only Enterprise OCI inventory comparison.

Planning only: no signature admission, activation,
runtime qualification or production authority.
"""
import argparse
import json
from pathlib import Path

from oci_transport import (
    read_bom,
    digest,
    require,
    FULL_ENTERPRISE_PROFILE,
)


def plan(base_raw, target_raw):
    base = read_bom(base_raw)
    target = read_bom(target_raw)

    require(
        base["classification"]
        == target["classification"]
        == FULL_ENTERPRISE_PROFILE,
        "Enterprise inventories required",
    )

    unchanged = []
    changed = []

    for role in sorted(base["images"]):
        old = base["images"][role]
        new = target["images"][role]

        if old == new:
            unchanged.append(role)
        else:
            changed.append({
                "role": role,
                "previous": old["manifest_digest"],
                "candidate": new["manifest_digest"],
            })

    return {
        "schema_version": 1,
        "classification": "V3_OCI_INCREMENTAL_PLAN",
        "base_bom_sha256": digest(base_raw),
        "target_bom_sha256": digest(target_raw),
        "base_source_sha": base["source_sha"],
        "target_source_sha": target["source_sha"],
        "unchanged": unchanged,
        "changed": changed,
        "unchanged_count": len(unchanged),
        "changed_count": len(changed),
        "qualification_required": True,
        "signature_verified": False,
        "activated": False,
        "production_authorized": False,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("base", type=Path)
    parser.add_argument("target", type=Path)
    args = parser.parse_args()

    print(json.dumps(
        plan(
            args.base.read_bytes(),
            args.target.read_bytes(),
        ),
        indent=2,
        sort_keys=True,
    ))
