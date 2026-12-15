"""Fail-closed contract for linking a measured NovaShop S3 Run to GAMMA screenshots.

This validator does not create links, rewrite captures, or grant LAB admission.
The manifest must be generated from independently collected originals.
"""
import argparse
import hashlib
import json
from pathlib import Path


class LinkRejected(ValueError):
    pass


def require(condition, reason):
    if not condition:
        raise LinkRejected(reason)


def validate(s3, gamma, manifest, screenshot_root):
    run = s3.get("snapshot", {}).get("run", {}).get("run_id")
    evidence = s3.get("snapshot", {}).get("evidence", [])
    require(isinstance(run, str) and run.startswith("RUN-"), "missing S3 Run")
    require(s3.get("result") == "PASS", "S3 sample not qualified")
    require(s3.get("operational_decision") == "DENY", "unexpected S3 decision")
    require(s3.get("production_authorized") is False, "production guard missing")
    require(gamma.get("live_service_readback") is True, "GAMMA is offline replay, not live S3 readback")
    require(gamma.get("production_authorized") is False, "GAMMA production guard missing")
    require(manifest.get("schema") == "E34_DEMO_RUN_LINK_V1", "unknown link schema")
    require(manifest.get("run_id") == run, "foreign Run")
    require(manifest.get("source_sha") == s3.get("source_sha") == gamma.get("source_sha"), "source SHA mismatch")
    require(manifest.get("operational_decision") == "DENY", "decision mismatch")
    expected = manifest.get("evidence")
    require(isinstance(expected, dict) and set(expected) == {"BASELINE", "FAULT", "REFRESH"}, "incomplete Evidence")
    require(isinstance(evidence, list) and len(evidence) == 3, "missing source Evidence receipts")
    require(all(isinstance(row, dict) and row.get("run_id") == run for row in evidence), "foreign Evidence Run")
    actual = {row.get("observation_role"): row.get("evidence_id") for row in evidence}
    require(set(actual) == set(expected) and all(expected[k] == actual[k] and isinstance(expected[k], str) and expected[k].startswith("EVD-") for k in expected), "Evidence identity mismatch")
    # An untrusted manifest alone cannot attest to a browser capture. The producer\n    # audit must independently identify the same Run and each capture digest.\n    require(gamma.get("run_id") == run, "GAMMA audit missing/foreign Run")\n    audit_captures = gamma.get("run_captures")\n    require(isinstance(audit_captures, list) and audit_captures, "GAMMA audit missing Run captures")\n    captures = manifest.get("captures")
    require(isinstance(captures, list) and captures, "missing captures")
    require(captures == audit_captures, "manifest not identical to GAMMA capture audit")\n    seen = set()
    for item in captures:
        require(isinstance(item, dict) and set(item) == {"file", "sha256", "run_id"}, "invalid capture record")
        name = item["file"]
        require(isinstance(name, str) and name and Path(name).name == name and name.endswith(".png") and name not in seen, "unsafe/duplicate capture")
        seen.add(name)
        require(item["run_id"] == run, "capture Run mismatch")
        sha = item["sha256"]
        require(isinstance(sha, str) and len(sha) == 64 and all(c in "0123456789abcdef" for c in sha), "invalid capture digest")
        file = screenshot_root / name
        require(file.is_file() and hashlib.sha256(file.read_bytes()).hexdigest() == sha, "capture digest mismatch")
    return {"result": "LINKED", "run_id": run, "capture_count": len(captures), "production_authorized": False}


def main():
    parser = argparse.ArgumentParser()
    for arg in ("s3", "gamma", "manifest", "screenshots"):
        parser.add_argument("--" + arg, required=True, type=Path)
    args = parser.parse_args()
    try:
        result = validate(*(json.loads(getattr(args, key).read_text()) for key in ("s3", "gamma", "manifest")), args.screenshots)
    except (LinkRejected, OSError, ValueError, TypeError, KeyError) as exc:
        print(json.dumps({"result": "NOT_LINKED", "reason": str(exc), "production_authorized": False}))
        raise SystemExit(1)
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
