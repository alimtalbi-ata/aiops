"""Read the three original E32 signals after the LAB action receipt is joined.

Use the existing Policy-side canonical reader and original preaction review.
No action, new inference, Verify write, replay, or Learn is performed here.
"""
from dependency_cache_policy_driver import CACHE_RESOURCE
from dependency_component_archive import digest, require
from policy.lab_authority import checked_dependency_context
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
