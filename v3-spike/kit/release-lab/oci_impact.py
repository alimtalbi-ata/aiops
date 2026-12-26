"""Conservative source impact analysis.

Planning only. Unknown dependencies block automatic reuse.
"""
import argparse
import json
import subprocess

from oci_transport import FULL_ENTERPRISE_SERVICES

APP_ROLES = {
    "core", "twin", "evidence", "policy", "worker"
}

QA_ROLES = {
    "capacity-client",
    "enterprise-owner",
    "enterprise-browser",
}

RULES = {
    "app/shared/": APP_ROLES | QA_ROLES,
    "app/requirements.txt": APP_ROLES | QA_ROLES,
    "app/core/": {"core", "enterprise-owner"},
    "app/twin/": {"twin"},
    "app/evidence/": {"evidence"},
    "app/policy/": {"policy", "gamma"} | QA_ROLES,
    "app/worker/": {"worker", "gamma", "e17-target"} | QA_ROLES,
    "v3-spike/qa/": QA_ROLES,
    "v3-spike/vertical/": {
        "gamma", "e17-target", "mattermost-callback"
    } | QA_ROLES,
    "v3-spike/kit/gamma-container.py": {"gamma"},
    "v3-spike/kit/gamma-enterprise.Dockerfile": {"gamma"},
    "v3-spike/kit/gamma.Dockerfile": {"gamma"},
    "v3-spike/kit/Dockerfile.enterprise-proxy-browser": {
        "enterprise-browser"
    },
    "v3-spike/kit/enterprise-proxy-client-lab.Dockerfile": {
        "enterprise-owner"
    },
    "v3-spike/kit/capacity-client-lab.Dockerfile": {
        "capacity-client"
    },
    "v3-spike/kit/mattermost-callback.Dockerfile": {
        "mattermost-callback"
    },
    "v3-spike/kit/mattermost-native-callback.py": {
        "mattermost-callback"
    },
    "v3-spike/kit/n8n/gateway.Dockerfile": {
        "n8n-intake"
    },
    "integration/n8n/v3/gateway.py": {
        "n8n-intake"
    },
}


def analyze(paths):
    affected = set()
    unknown = []
    matches = {}

    for path in sorted(set(paths)):
        roles = set()

        for rule, values in RULES.items():
            if path == rule or (
                rule.endswith("/") and path.startswith(rule)
            ):
                roles.update(values)

        if roles:
            affected.update(roles)
            matches[path] = sorted(roles)
        else:
            unknown.append(path)

    if "worker" in affected:
        affected.update(QA_ROLES | {"e17-target"})

    blocked = bool(unknown)

    return {
        "classification": "V3_OCI_SOURCE_IMPACT_PLAN",
        "schema_version": 1,
        "affected_images": sorted(affected),
        "affected_runtime_candidates": sorted(
            affected - QA_ROLES
        ),
        "affected_qa_images": sorted(
            affected & QA_ROLES
        ),
        "potentially_reusable_images": sorted(
            FULL_ENTERPRISE_SERVICES - affected
        ) if not blocked else [],
        "matched_paths": matches,
        "unknown_paths": unknown,
        "unknown_paths_blocked": blocked,
        "automatic_reuse_blocked": True,
        "dependency_inventory_complete": False,
        "automatic_execution_authorized": False,
        "production_authorized": False,
    }


def changed_paths(base, target):
    raw = subprocess.check_output([
        "git", "diff", "--no-renames",
        "--name-only", "-z", base, target, "--"
    ])
    return [
        p.decode("utf-8", errors="strict")
        for p in raw.split(b"\0") if p
    ]


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("base")
    parser.add_argument("target")
    args = parser.parse_args()

    print(json.dumps(
        analyze(changed_paths(args.base, args.target)),
        indent=2,
        sort_keys=True,
    ))
