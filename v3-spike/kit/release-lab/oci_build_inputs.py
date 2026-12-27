"""Deterministic component build-input fingerprints.

Read-only planning; no build, activation or signature authority.
"""
import argparse
import hashlib
import json
import re
import subprocess


CONTEXTS = {
    "core": ["app/core", "app/shared", "app/requirements.txt"],
    "worker": ["app/worker", "app/shared", "app/requirements.txt"],
    "policy": ["app/policy", "app/shared", "app/requirements.txt"],
    "evidence": ["app/evidence", "app/shared", "app/requirements.txt"],
    "twin": ["app/twin", "app/shared", "app/requirements.txt"],
    "enterprise-browser": [
        "app/requirements.txt",
        "app/shared",
        "app/worker",
        "app/policy",
        "v3-spike/vertical",
        "v3-spike/qa",
        "v3-spike/kit/Dockerfile.enterprise-proxy-browser",
        "v3-spike/kit/release-lab/enterprise-console-appliances.sh",
    ],
}


def canonical(value):
    return json.dumps(
        value, sort_keys=True, separators=(",", ":")
    ).encode()


def fingerprint(role, files, parent_digest, parameters):
    if role not in CONTEXTS:
        raise ValueError("unreviewed build context")

    if not re.fullmatch(
        r"sha256:[a-f0-9]{64}", parent_digest
    ):
        raise ValueError("exact parent digest required")

    if not files:
        raise ValueError("empty build context")

    payload = {
        "schema_version": 1,
        "role": role,
        "files": files,
        "parent_digest": parent_digest,
        "parameters": parameters,
        "platform": "linux/amd64",
    }

    return "sha256:" + hashlib.sha256(
        canonical(payload)
    ).hexdigest()


def inventory(source, role):
    if role not in CONTEXTS:
        raise ValueError("unreviewed build context")

    commit = subprocess.check_output([
        "git", "rev-parse", "--verify",
        source + "^{commit}"
    ], text=True).strip()

    files = {}

    for path in CONTEXTS[role]:
        raw = subprocess.check_output([
            "git", "ls-tree", "-r", "-z",
            commit, "--", path
        ])

        if not raw:
            raise ValueError("missing input: " + path)

        for item in raw.split(b"\0"):
            if not item:
                continue

            meta, name = item.split(b"\t", 1)
            mode, kind, oid = meta.decode().split()

            if kind != "blob" or mode not in (
                "100644", "100755"
            ):
                raise ValueError("unsupported build input")

            data = subprocess.check_output([
                "git", "cat-file", "blob", oid
            ])

            files[name.decode("utf-8")] = {
                "mode": mode,
                "sha256": hashlib.sha256(data).hexdigest(),
            }

    return commit, files


def describe(source, role, parent_digest, parameters):
    commit, files = inventory(source, role)

    return {
        "classification": "V3_OCI_BUILD_INPUT_CANDIDATE",
        "source_sha": commit,
        "role": role,
        "file_count": len(files),
        "fingerprint": fingerprint(
            role, files, parent_digest, parameters
        ),
        "files": files,
        "dependency_inventory_complete": False,
        "automatic_reuse_authorized": False,
        "production_authorized": False,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source")
    parser.add_argument("role", choices=sorted(CONTEXTS))
    parser.add_argument("--parent-digest", required=True)
    parser.add_argument("--parameters", default="{}")
    args = parser.parse_args()

    print(json.dumps(
        describe(
            args.source,
            args.role,
            args.parent_digest,
            json.loads(args.parameters),
        ),
        sort_keys=True,
        indent=2,
    ))
