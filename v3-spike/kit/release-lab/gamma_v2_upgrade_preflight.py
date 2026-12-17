"""Read-only preflight for the retained 17-service Enterprise LAB."""
import argparse
import json
from pathlib import Path
from gamma_v2_upgrade_compose import check_compose
from gamma_v2_upgrade_inventory import enterprise
from gamma_v2_upgrade_continuity import mount_identity
from gamma_v2_upgrade_state import validate_state
from gamma_v2_upgrade_plan import PINS, base_identity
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
        if (row["image_reference"] != expected or expected != current[name]["reference"]
                or row["image_id"] != current[name]["engine_image_id"] or not row["running"]):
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
            "pending": ["database restore startup", "compose compatibility",
                        "volume mount continuity", "secret continuity",
                        "isolated import and rollback rehearsal"]}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("current", type=Path)
    parser.add_argument("target", type=Path)
    parser.add_argument("project")
    args = parser.parse_args()
    source, current = admitted(args.current)
    delta = plan(args.current, args.target)
    live = enterprise(args.project)
    report = reconcile(current, delta, live)
    mount_identity(live)
    _, pins = base_identity(PINS / "e17-named-ab91c2c9.json")
    validate_state(args.current, live, source, pins.bom_sha)
    target, new = admitted(args.target, PINS / "gamma-status-v2-8fd050c6.json")
    if target != delta["target"] or source != delta["source"]:
        raise ValueError("release identity changed")
    check_compose(args.current.absolute(), args.target.absolute(), live, current, new)
    report["pending"].remove("compose compatibility")
    report.update(compose_delta_verified=True, live_compose_environment_matched=True,
                  source=source, target=delta["target"], snapshot=live,
                  private_layout_verified=True, secret_continuity_verified=False,
                  local_repo_digests_verified=True, rollback_rehearsed=False,
                  rollback_images={name: current[name]["reference"] for name in sorted(CHANGED_ACTIVE)})
    print(json.dumps(report, indent=2, sort_keys=True))

if __name__ == "__main__":
    main()
