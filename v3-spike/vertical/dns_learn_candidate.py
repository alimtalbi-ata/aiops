"""Build an unprivileged learning candidate, not a persisted knowledge record."""
import hashlib
import json
from dns_verify_binding import bind_verification

def learning_candidate(receipt, before, after, *, now):
    verdict = bind_verification(receipt, before, after, now=now)
    def digest(value):
        return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()
    record = {
        "schema": "dns-learning-candidate/v1",
        "tenant_id": verdict["tenant_id"],
        "incident_id": verdict["incident_id"],
        "target_id": verdict["target_id"],
        "original_run_id": verdict["original_run_id"],
        "comparison_run_id": verdict["comparison_run_id"],
        "action": "RESET_LAB_DNS_FIXTURE",
        "outcome": verdict["status"],
        "before_failure_pct": verdict["before_failure_pct"],
        "after_failure_pct": verdict["after_failure_pct"],
        "receipt_sha256": digest(receipt),
        "before_sha256": digest(before),
        "after_sha256": digest(after),
        "knowledge_state": "UNVALIDATED_LAB_OBSERVATION",
        "automatic_reuse_authorized": False,
        "production_authorized": False,
        "causality_established": False,
    }
    return {**record, "candidate_sha256": digest(record)}
