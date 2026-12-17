"""Fail-closed contract for linking a measured NovaShop S3 Run to GAMMA screenshots.

This validator does not create links, rewrite captures, or grant LAB admission.
The manifest must be generated from independently collected originals.
"""
import argparse
import hashlib
import json
import re
from pathlib import Path


class LinkRejected(ValueError):
    pass


def require(condition, reason):
    if not condition:
        raise LinkRejected(reason)


def validate(s3, gamma, manifest, screenshot_root):
    run = s3.get("snapshot", {}).get("run", {}).get("run_id")
    evidence = s3.get("snapshot", {}).get("evidence", [])
    require(isinstance(run, str) and re.fullmatch(r"RUN-[A-F0-9]{16}", run) is not None, "missing S3 Run")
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
    require(len({row.get("observation_role") for row in evidence}) == 3, "duplicate Evidence roles")
    require(len({row.get("evidence_id") for row in evidence}) == 3, "duplicate Evidence IDs")
    actual = {row.get("observation_role"): row.get("evidence_id") for row in evidence}
    require(set(actual) == set(expected) and all(expected[k] == actual[k] and isinstance(expected[k], str) and re.fullmatch(r"EVD-[A-F0-9]{16}", expected[k]) is not None for k in expected), "Evidence identity mismatch")
    # An untrusted manifest alone cannot attest to a browser capture. The producer
    # audit must independently identify the same Run and each capture digest.
    require(gamma.get("run_id") == run, "GAMMA audit missing/foreign Run")
    readback = gamma.get("live_readback")
    require(isinstance(readback, dict), "missing live readback receipt")
    require(readback.get("run_id") == run, "foreign live readback Run")
    require(readback.get("source") == "HTTP_RESPONSE", "readback not backed by HTTP response")
    require(readback.get("dom_run_id") == run, "DOM Run differs from HTTP response")
    require(readback.get("new_http_requests", 0) > 0, "offline DOM readback is not live")
    audit_captures = gamma.get("run_captures")
    require(isinstance(audit_captures, list) and audit_captures, "GAMMA audit missing Run captures")
    captures = manifest.get("captures")
    require(isinstance(captures, list) and captures, "missing captures")
    require(captures == audit_captures, "manifest not identical to GAMMA capture audit")
    seen = set()
    for item in captures:
        require(isinstance(item, dict) and set(item) == {"file", "sha256", "run_id"}, "invalid capture record")
        name = item["file"]
        require(isinstance(name, str) and name and Path(name).name == name and name.endswith(".png") and name not in seen, "unsafe/duplicate capture")
        seen.add(name)
        require(item["run_id"] == run, "capture Run mismatch")
        sha = item["sha256"]
        require(isinstance(sha, str) and len(sha) == 64 and all(c in "0123456789abcdef" for c in sha), "invalid capture digest")
        file = screenshot_root / name
        # A digest match must not allow a capture symlink to escape the audited directory.
        require(not file.is_symlink(), "capture symlink rejected")
        require(file.is_file() and hashlib.sha256(file.read_bytes()).hexdigest() == sha, "capture digest mismatch")
    return {"result": "LINKED", "run_id": run, "capture_count": len(captures), "production_authorized": False}



def build_manifest(s3, gamma, screenshot_root):
    """Derive a candidate from source receipts; validate before returning it."""
    evidence = s3.get("snapshot", {}).get("evidence", [])
    require(isinstance(evidence, list), "invalid S3 Evidence receipts")
    manifest = {
        "schema": "E34_DEMO_RUN_LINK_V1",
        "run_id": s3.get("snapshot", {}).get("run", {}).get("run_id"),
        "source_sha": s3.get("source_sha"),
        "operational_decision": s3.get("operational_decision"),
        "evidence": {row["observation_role"]: row["evidence_id"] for row in evidence
                     if isinstance(row, dict) and "observation_role" in row and "evidence_id" in row},
        "captures": gamma.get("run_captures"),
    }
    validate(s3, gamma, manifest, screenshot_root)
    return manifest


def main():
    parser = argparse.ArgumentParser()
    for arg in ("s3", "gamma", "manifest", "screenshots"):
        parser.add_argument("--" + arg, required=(arg != "manifest"), type=Path)
    parser.add_argument("--emit-manifest", type=Path, help="write only after validated live source receipts")
    args = parser.parse_args()
    if not args.emit_manifest and args.manifest is None:
        parser.error("--manifest required unless --emit-manifest is set")
    try:
        s3 = json.loads(args.s3.read_text())
        gamma = json.loads(args.gamma.read_text())
        if args.emit_manifest:
            candidate = build_manifest(s3, gamma, args.screenshots)
            # Refuse to overwrite any existing evidence or candidate.
            with args.emit_manifest.open("x", encoding="utf-8") as output:
                json.dump(candidate, output, indent=2, sort_keys=True)
                output.write("\n")
            result = {"result": "LINKED", "run_id": candidate["run_id"], "production_authorized": False}
        else:
            result = validate(s3, gamma, json.loads(args.manifest.read_text()), args.screenshots)
    except (LinkRejected, OSError, ValueError, TypeError, KeyError) as exc:
        print(json.dumps({"result": "NOT_LINKED", "reason": str(exc), "production_authorized": False}))
        raise SystemExit(1)
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
