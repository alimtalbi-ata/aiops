"""Read the three original E32 signals after the LAB action receipt is joined.

Use the existing Policy-side canonical reader and original preaction review.
No action, new inference, Verify write, replay, or Learn is performed here.
"""
import http.client
import json
import os
from pathlib import Path
import sys

from dependency_cache_canonical_snapshot import FILENAME, open_for_join
from dependency_cache_policy_driver import CACHE_RESOURCE
from dependency_component_archive import digest, require
from policy.lab_authority import checked_dependency_context, e32_cache_readers, request_json
from worker.v3_autonomous_contract import match

IDENTITY = ("run_id", "incident_id", "review_id", "target_id", "plan_sha256")


def canonical_after_join(joined, review, prepared, source_sha, read_run, read_evidence):
    """Match independently re-read original signals to a trusted joined LAB receipt."""
    require(type(joined) is dict and type(review) is dict and type(prepared) is dict
            and match(source_sha, r"[a-f0-9]{40}") and joined.get("source_sha") == source_sha
            and joined.get("classification") == "E32_CACHE_RECIPE_RECEIPTS_JOINED_ONLY"
            and joined.get("resource") == CACHE_RESOURCE
            and joined.get("component_verdict") in ("RECOVERED", "NOT_RECOVERED")
            and all(joined.get(k) is False for k in ("production_authorized", "learn_eligible",
                "canonical_evidence_qualified", "signed_installation_qualified"))
            and all(match(joined.get(k), r"[a-f0-9]{64}") for k in (
                "action_sha256", "policy_readback_sha256", "temporal_history_sha256", "verify_record_sha256"))
            and match(joined.get("admission_id"), r"LAB-[a-f0-9]{32}"),
            "foreign or incomplete joined E32 receipt")
    require(all(joined.get(k) == prepared.get(k) for k in IDENTITY if k != "plan_sha256")
            and joined.get("plan_sha256") == digest(prepared), "review plan does not bind joined receipt")
    canonical = checked_dependency_context(review, prepared, read_run, read_evidence)
    require(canonical.get("classification") == "E32_POLICY_CANONICAL_READBACK_ONLY"
            and canonical.get("evidence_count") == 3 and canonical.get("resource") == CACHE_RESOURCE
            and canonical.get("operational_decision") == "DENY"
            and all(canonical.get(k) == joined[k] for k in IDENTITY),
            "canonical context does not bind joined receipt")
    refs = review["binding"]["bindings"]
    return {"classification": "E32_CACHE_ORIGINAL_SIGNALS_READBACK_ONLY",
            "source_sha": source_sha, **{k: canonical[k] for k in IDENTITY},
            "incident_type": "CACHE_CONNECTION_FAILURE", "resource": CACHE_RESOURCE,
            "original_signals": {alias: {"evidence_id": refs[alias]["evidence_id"],
                                          "payload_hash": refs[alias]["payload_hash"]}
                                 for alias in ("O001", "O002", "O003")},
            "joined_receipt_sha256": digest(joined), "action_sha256": joined["action_sha256"],
            "verify_record_sha256": joined["verify_record_sha256"],
            "component_verdict": joined["component_verdict"],
            "operational_decision": "DENY", "production_authorized": False, "learn_eligible": False,
            "post_action_evidence_created": False, "signed_installation_qualified": False}


def reread_private_snapshot(joined, snapshot, source_sha, env, *, transport=request_json):
    """Use only the authenticated, fixed destinations the Policy reader already has."""
    token = env.get("V3_LAB_TOKEN")
    require(env.get("AIOPS_V3_E32_CANONICAL_RECEIPT_READER") == "1"
            and match(token, r"[a-f0-9]{64}") and match(source_sha, r"[a-f0-9]{40}")
            and not any(env.get(k) for k in ("V3_E32_CACHE_ISSUER_TOKEN",
                "V3_E32_CACHE_CONSUMER_TOKEN", "V3_E32_CACHE_OWNER_READER_TOKEN",
                "V3_DEPENDENCY_ACTIVITY_TOKEN", "V3_DEPENDENCY_READBACK_TOKEN",
                "V3_DEPENDENCY_POLICY_READBACK_TOKEN", "AIOPS_INTERNAL_TOKEN")),
            "invalid read-only canonical profile")
    prepared, review = open_for_join(snapshot, joined, source_sha)
    read_run, read_evidence = e32_cache_readers(env={
        "AIOPS_V3_E32_POLICY_READBACK":"1","AIOPS_INTERNAL_TOKEN":token}, transport=transport)
    return canonical_after_join(joined, review, prepared, source_sha, read_run, read_evidence)


def main():
    try:
        require(len(sys.argv) == 1, "fixed canonical inputs")
        source_sha = os.environ.get("V3_CLIENT_SOURCE_SHA")
        require(Path("/lab/source-sha").read_text().strip() == source_sha, "foreign receiver image")
        raw = sys.stdin.buffer.read(8193)
        require(0 < len(raw) <= 8192, "joined receipt size")
        def unique(rows):
            out = {}
            for k,v in rows:
                require(k not in out, "duplicate joined receipt key")
                out[k] = v
            return out
        joined = json.loads(raw,object_pairs_hook=unique)
        snapshot = Path("/state/e32-lab/e32-verify-service/1-CACHE_CONNECTION_FAILURE") / FILENAME
        result = reread_private_snapshot(joined, snapshot, source_sha, os.environ)
    except (OSError, ValueError, TypeError, KeyError, http.client.HTTPException):
        # Never publish private state paths, HTTP contents or credentials.
        raise SystemExit("E32_CANONICAL_RECEIPT_READBACK_REJECTED") from None
    print(json.dumps(result,sort_keys=True))


if __name__ == "__main__":
    main()
