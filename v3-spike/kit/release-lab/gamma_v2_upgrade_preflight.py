"""Read-only preflight for the retained 17-service Enterprise LAB."""
import argparse
import json
from pathlib import Path
from gamma_v2_upgrade_inventory import inventory
from gamma_v2_upgrade_plan import admitted, plan, CHANGED_ACTIVE

SERVICES = set("alertmanager core evidence gamma glpi glpi-db grafana n8n n8n-intake policy postgres prometheus temporal temporal-postgres temporal-ui twin worker".split())

def reconcile(current, delta, live):
    if set(live["services"]) != SERVICES or len(live["volumes"]) != 9:
        raise ValueError("unexpected retained project topology")
    if set(delta["changed"]) & SERVICES != CHANGED_ACTIVE:
        raise ValueError("unexpected active delta")
    for name, row in live["services"].items():
        digest = current[name]["manifest_digest"]
        if not digest.startswith("sha256:"):
            raise ValueError("invalid manifest digest")
        expected = "127.0.0.1:15080/aiops-v3/" + name + "@" + digest
        if row["image_reference"] != expected or not row["running"]:
            raise ValueError("unexpected running service: " + name)
        if row["health"] not in (None, "healthy"):
            raise ValueError("unhealthy service: " + name)
    return {"classification": "READ_ONLY_PREFLIGHT",
            "project": live["project"], "daemon": live["daemon"],
            "services": sorted(SERVICES), "volumes": live["volumes"],
            "active_changes": sorted(CHANGED_ACTIVE),
            "image_references_matched": True,
            "migration_authorized": False, "runtime_qualified": False,
            "production_authorized": False,
            "pending": ["image ID and RepoDigests verification",
                        "volume mount continuity", "secret continuity",
                        "isolated import and rollback rehearsal"]}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("current", type=Path)
    parser.add_argument("target", type=Path)
    parser.add_argument("project")
    args = parser.parse_args()
    _, current = admitted(args.current)
    delta = plan(args.current, args.target)
    print(json.dumps(reconcile(current, delta, inventory(args.project)), indent=2))

if __name__ == "__main__":
    main()
