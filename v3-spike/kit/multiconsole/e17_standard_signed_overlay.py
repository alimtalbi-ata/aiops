"""Generate a source-free Compose fragment for the signed E17 standard LAB.

Offline only: validates pinned artifact bytes, writes no credentials, and
does not start any service. It must not be used by a canonical deployment.

The caller must use a fresh isolated Compose project and daemon, verify
local image IDs, prepare two distinct fresh private audit volumes, provide
distinct ephemeral tokens, and supply independently attested v3-e28-a and
v3-e28-c model services on the internal backend. Neither those models nor a
new run are attested here. A result qualifies only the E17 disposable HTTP
fixture: one independent Policy issue/consume, one workflow, zero HITL,
and measured Verify. It never authorizes production or the E32 cache.
"""
import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import zipfile

SOURCE = "459032dc5a0c4ee6730b702cf72f646071d36ae4"
SIGNED = "0ba2dd5251c89bd5a18c652041909b9b72b40a5ef1d93ce9faed923ef5afa343"
RECEIVER = "079801ae93dca9d1efaad5921d0425a6f227da19dc49dafa408a3f8c8d69a883"
PRODUCER_RUN = 47651108133
PROFILE = "E17_DISPOSABLE_LAB_V1"
TARGET = "http://e17-target:816"
TOKEN_NAMES = ("V3_LAB_POLICY_ISSUER_TOKEN", "V3_LAB_POLICY_CONSUMER_TOKEN",
               "V3_LAB_POLICY_CONTEXT_TOKEN")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def exact_zip(path, size, digest):
    require(path.is_file() and not path.is_symlink() and path.stat().st_size == size,
            "wrong exact input archive")
    raw = path.read_bytes()
    require(len(raw) == size and sha(raw) == digest, "wrong exact archive digest")
    z = zipfile.ZipFile(io.BytesIO(raw))
    try:
        require(z.testzip() is None and len(z.namelist()) == len(set(z.namelist())),
                "invalid signed input archive")
        return z
    except Exception:
        z.close()
        raise


def bound_target(signed_path, receiver_path):
    with exact_zip(signed_path, 5519475, SIGNED) as p, exact_zip(receiver_path, 3098767, RECEIVER) as r:
        # Exact byte identities above pin the previously verified Ed25519 receipt.
        statement = json.loads(p.read("proof/auth/manifest.json"))
        signature = json.loads(p.read("proof/signature.json"))
        bom_raw = p.read("proof/image-bom.json")
        bom = json.loads(bom_raw)
        cold_raw = r.read("receipt.json")
        cold = json.loads(cold_raw)
        episodes = json.loads(r.read("business/enterprise-cold-runtime-status.json"))
        require(signature["result"] == "PASS" and signature["statement"] == statement
                and all(o["source_sha"] == SOURCE and o["production_authorized"] is False
                        for o in (statement, bom, cold, episodes)), "wrong LAB source")
        require(cold["result"] == episodes["result"] == "PASS"
                and cold["producer_run"] == PRODUCER_RUN
                and cold["images"] == len(bom["images"]) == 17
                and cold["receiver_daemon"] == episodes["receiver_daemon"] != statement["producer_daemon_id"]
                and cold["archive_sha256"] == episodes["archive_sha256"] == statement["archive_sha256"]
                and cold["bom_sha256"] == episodes["bom_sha256"] == statement["bom_sha256"] == "sha256:"+sha(bom_raw)
                and episodes["cold_receiver_receipt_sha256"] == "sha256:"+sha(cold_raw),
                "wrong cold installation provenance")
        row = bom["images"]["e17-target"]
        ref = row["reference"]
        require(re.fullmatch(r"127\.0\.0\.1:15080/aiops-v3/e17-target@sha256:[a-f0-9]{64}", ref)
                and ref.endswith("@"+row["manifest_digest"]), "wrong E17 target digest")
        return ref


def required(name):
    return "${" + name + ":?required in disposable E17 LAB}"


def build_overlay(signed_path, receiver_path):
    target = bound_target(signed_path, receiver_path)
    tokens = {name: required(name) for name in TOKEN_NAMES}
    profile = {"AIOPS_LAB_AUTONOMY_PROFILE": PROFILE}
    activity = {"AIOPS_V3_E17_TARGET": TARGET,
                "V3_E17_ACTIVITY_TOKEN": required("V3_E17_ACTIVITY_TOKEN")}
    return {
        "services": {
            "policy": {"pull_policy": "never", "environment": profile | tokens,
                       "volumes": ["lab-policy-audit:/var/lib/aiops-lab-policy"]},
            "worker": {"pull_policy": "never", "environment": profile | activity},
            "e17-target": {
                "image": target, "pull_policy": "never", "profiles": ["e17-standard-ci"],
                "command": ["autonomous-campaign"],
                "user": "1000:1000", "read_only": True, "tmpfs": ["/tmp:mode=1777"],
                "environment": profile | tokens | activity | {
                    "GITHUB_ACTIONS": "true", "AIOPS_INTERNAL_TOKEN": required("V3_LAB_TOKEN"),
                    "PYTHONDONTWRITEBYTECODE": "1", "NO_PROXY": "127.0.0.1,localhost"},
                "volumes": ["e17-audit:/audit"], "networks": ["backend"],
                "cap_drop": ["ALL"], "security_opt": ["no-new-privileges:true"]},
        },
        "volumes": {
            "lab-policy-audit": {"external": True, "name": required("V3_LAB_POLICY_VOLUME")},
            "e17-audit": {"external": True, "name": required("V3_AUTONOMOUS_AUDIT_VOLUME")},
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("signed_zip", type=Path)
    parser.add_argument("receiver_zip", type=Path)
    args = parser.parse_args()
    print(json.dumps(build_overlay(args.signed_zip, args.receiver_zip), indent=2, sort_keys=True))
