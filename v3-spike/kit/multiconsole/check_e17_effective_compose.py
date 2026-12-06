"""Check resolved Docker Compose JSON for the signed E17 standard LAB.

Read the effective config via stdin inside CI; it contains credentials.
Never print it, include it in a diagnostic, or upload it as an artifact.
This validates the configuration only, not a live daemon or fresh volumes.
"""
import json
from pathlib import Path
import re
import sys
from e17_standard_signed_overlay import SOURCE, PROFILE, TARGET, TOKEN_NAMES

ROLES = ("policy", "worker", "e17-target")
MOUNTS = {"policy": ("lab-policy-audit", "/var/lib/aiops-lab-policy"),
          "e17-target": ("e17-audit", "/audit")}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def validate(cfg, bom):
    require(bom["source_sha"] == SOURCE and bom["production_authorized"] is False,
            "wrong source BOM")
    services = cfg["services"]
    require(cfg["networks"]["backend"]["internal"] is True,
            "E17 backend not internal")
    for role in ROLES:
        service = services[role]
        require(service["image"] == bom["images"][role]["reference"]
                and service["pull_policy"] == "never",
                "signed service image mismatch")
        require(set(service["networks"]) == {"backend"} and not any(
            service.get(k) for k in ("build", "ports", "network_mode", "privileged", "devices")),
            "public or modified E17 service")
        require(service["environment"]["AIOPS_LAB_AUTONOMY_PROFILE"] == PROFILE,
                "wrong disposable profile")
    p, w, t = (services[role]["environment"] for role in ROLES)
    require(all(p[k] == t[k] for k in TOKEN_NAMES)
            and not set(w).intersection(TOKEN_NAMES),
            "Policy credential separation mismatch")
    require(w["V3_E17_ACTIVITY_TOKEN"] == t["V3_E17_ACTIVITY_TOKEN"]
            and p["AIOPS_INTERNAL_TOKEN"] == w["AIOPS_INTERNAL_TOKEN"] == t["AIOPS_INTERNAL_TOKEN"]
            and w["AIOPS_V3_E17_TARGET"] == t["AIOPS_V3_E17_TARGET"] == TARGET,
            "E17 credential or target mismatch")
    values = [p[k] for k in TOKEN_NAMES] + [w["V3_E17_ACTIVITY_TOKEN"], t["AIOPS_INTERNAL_TOKEN"]]
    require(all(isinstance(x, str) and re.fullmatch(r"[a-f0-9]{64}", x) for x in values)
            and len(set(values)) == len(values),
            "E17 credentials are missing or reused")
    require(not services["worker"].get("volumes"), "unexpected Worker mount")
    names = []
    for role, (volume, target) in MOUNTS.items():
        mounts = services[role].get("volumes", [])
        require(len(mounts) == 1 and
                (mounts[0]["type"], mounts[0]["source"], mounts[0]["target"]) == ("volume", volume, target),
                "unexpected E17 audit mount")
        spec = cfg["volumes"][volume]
        require(spec["external"] is True and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{1,63}", spec["name"]),
                "missing dedicated named audit volume")
        names.append(spec["name"])
    require(len(set(names)) == len(names)
            and all(v["name"] not in names for key, v in cfg["volumes"].items()
                    if key not in {x[0] for x in MOUNTS.values()} and "name" in v),
            "collision of audit volumes")
    target = services["e17-target"]
    require(target["command"] == ["autonomous-campaign"]
            and target["profiles"] == ["e17-standard-ci"] and target["user"] == "1000:1000"
            and target["read_only"] is True and not target.get("entrypoint")
            and "ALL" in target["cap_drop"], "wrong signed E17 entry point or identity")
    return {"classification": "E17_EFFECTIVE_COMPOSE_FENCE_ONLY", "result": "PASS",
            "source_sha": SOURCE, "distinct_credentials": len(values),
            "separate_audit_volumes": len(names), "runtime_attested": False,
            "execution_authorized": False, "production_authorized": False}


if __name__ == "__main__":
    try:
        if len(sys.argv) != 2:
            raise ValueError("missing exact BOM")
        raw = sys.stdin.buffer.read(1048577)
        require(0 < len(raw) <= 1048576, "invalid Compose input size")
        result = validate(json.loads(raw), json.loads(Path(sys.argv[1]).read_text()))
    except (KeyError, OSError, TypeError, ValueError):
        # Do not echo token values, offending input paths, or JSON parse context.
        raise SystemExit("E17_EFFECTIVE_COMPOSE_REFUSED") from None
    print(json.dumps(result, sort_keys=True))
