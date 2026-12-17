"""Read-only signed BOM delta planner; not a migration authorization."""
import argparse
import importlib
import json
from pathlib import Path
from gamma_v2_base_identity import base_identity

HERE = Path(__file__).resolve().parent
PINS = HERE.parents[2] / ".github/lab-pins"
CHANGED_ACTIVE = {"core", "twin", "evidence", "policy", "worker", "gamma", "n8n-intake"}

def admitted(root, v2=None):
    source, expected = base_identity(PINS / "e17-named-ab91c2c9.json", v2_pins=v2)
    _, _, bom, _ = importlib.import_module("full-enterprise-cold-oci").admit(
        root, expected, source=source, named_e17=True)
    return source, bom["images"]

def plan(current, target):
    old_source, old = admitted(current)
    new_source, new = admitted(target, PINS / "gamma-status-v2-8fd050c6.json")
    if set(old) != set(new) or len(old) != 24:
        raise ValueError("unexpected image inventory")
    changed = sorted(k for k in old if old[k]["manifest_digest"] != new[k]["manifest_digest"])
    if not CHANGED_ACTIVE <= set(changed):
        raise ValueError("unexpected active image delta")
    return {
        "classification": "SIGNED_BOM_DELTA_ONLY",
        "source": old_source, "target": new_source,
        "changed": changed,
        "unchanged": sorted(set(old) - set(changed)),
        "expected_active_changes": sorted(CHANGED_ACTIVE),
        "migration_authorized": False,
        "runtime_qualified": False,
        "production_authorized": False,
        "pending": ["live project binding", "volume and secret continuity",
                    "compose compatibility", "isolated registry import",
                    "database restore startup", "rollback rehearsal"],
    }

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("current", type=Path)
    parser.add_argument("target", type=Path)
    args = parser.parse_args()
    print(json.dumps(plan(args.current, args.target), indent=2, sort_keys=True))

if __name__ == "__main__":
    main()
