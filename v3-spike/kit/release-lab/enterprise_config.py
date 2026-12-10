"""Validate a single LAB deployment configuration and print a non-executing plan."""
import argparse
import json
from pathlib import Path
import re
from runtime_payload import json_unique, read_regular, require
from oci_size_report import GROUPS

MODULES = ("core", "observability", "n8n", "glpi", "mattermost")

def plan(doc):
    require(isinstance(doc, dict) and set(doc) == {"environment", "project", "modules", "ports", "mattermost_binding_dir"}, "unexpected configuration keys")
    require(doc["environment"] == "lab", "synthetic LAB only")
    project = doc["project"]
    require(isinstance(project, str) and re.fullmatch(r"v3-lab-[a-z0-9][a-z0-9-]{0,40}", project), "invalid LAB project")
    modules = doc["modules"]
    require(isinstance(modules, dict) and set(modules) == set(MODULES)
            and all(type(v) is bool for v in modules.values()) and modules["core"], "invalid module selection")
    require(not modules["n8n"] or modules["observability"], "n8n requires observability in this receiver")
    ports = doc["ports"]
    require(isinstance(ports, dict) and set(ports) == {"glpi", "mattermost"}, "unexpected port keys")
    require(all(type(v) is int and 1024 <= v <= 65535 and v != 18080 for v in ports.values())
            and len(set(ports.values())) == 2, "invalid or overlapping application ports")
    binding = doc["mattermost_binding_dir"]
    require((binding is None and not modules["mattermost"]) or
            (modules["mattermost"] and isinstance(binding, str)
             and re.fullmatch(r"/[A-Za-z0-9_./-]+", binding)
             and ".." not in Path(binding).parts), "explicit private Mattermost binding required")
    roles = set(GROUPS["core"])
    steps = [{"operation": "install", "module": "core"}]
    for name in MODULES[1:]:
        if not modules[name]:
            continue
        selected = GROUPS["observability"] if name == "observability" else {
            role for role in GROUPS["business"] if role == name or role.startswith(name + "-")}
        require(selected and not roles & selected, "invalid image role partition")
        roles |= selected
        item = {"operation": "enable", "module": name}
        if name in ports:
            item["port"] = ports[name]
        if name == "mattermost":
            item["requires_private_relay"] = True
        steps.append(item)
    return {"classification": "V3_ENTERPRISE_LAB_CONFIG_PLAN_ONLY", "project": project,
            "steps": steps, "image_roles": sorted(roles), "image_count": len(roles),
            "execution_performed": False, "production_authorized": False}

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("config", type=Path)
    try:
        args = p.parse_args()
        print(json.dumps(plan(json_unique(read_regular(args.config, 65536))), sort_keys=True, indent=2))
    except (OSError, ValueError, TypeError, KeyError) as error:
        raise SystemExit("V3_ENTERPRISE_CONFIG_REJECTED: " + type(error).__name__) from None
