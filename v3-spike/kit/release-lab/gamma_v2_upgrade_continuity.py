"""Compare mount identity, not data integrity. No Docker writes."""
import argparse
import json
from pathlib import Path
from gamma_v2_upgrade_state import validate_layout

def mount_identity(snapshot):
    validate_layout(snapshot)
    result = {}
    for service, row in snapshot["services"].items():
        mounts = row["volumes"]
        by_destination = {}
        for mount in mounts:
            dest = mount["destination"]
            if dest in by_destination:
                raise ValueError("duplicate mount destination")
            by_destination[dest] = (mount["name"], mount["rw"])
        result[service] = by_destination
    actual = {name for mounts in result.values() for name, rw in mounts.values()}
    if len(snapshot["volumes"]) != 9 or len(actual) != 9 or actual != set(snapshot["volumes"]):
        raise ValueError("inconsistent nine-volume inventory")
    return result

def compare(before, after):
    before = before.get("snapshot", before)
    after = after.get("snapshot", after)
    for key in ("project", "daemon"):
        if not before[key] or before[key] != after[key]:
            raise ValueError("changed " + key)
    if mount_identity(before) != mount_identity(after):
        raise ValueError("persistent mount identity changed")
    return {"classification": "MOUNT_IDENTITY_MATCH_ONLY",
            "volume_count": 9, "migration_authorized": False,
            "data_integrity_verified": False, "secret_continuity_verified": False,
            "production_authorized": False}

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("before", type=Path)
    p.add_argument("after", type=Path)
    args = p.parse_args()
    print(json.dumps(compare(json.loads(args.before.read_text()),
                             json.loads(args.after.read_text())), indent=2))
