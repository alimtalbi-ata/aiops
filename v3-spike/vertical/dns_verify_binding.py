"""Read-only binding check. Inputs must come from trusted runtime readers.
No admission, authentication, persistence or execution is implemented here.
"""
from datetime import datetime, timezone
from dns_component_verify import verify_dns

def bind_verification(receipt, before, after, *, now):
    def require(ok, message):
        if not ok:
            raise ValueError(message)
    def stamp(value):
        if not isinstance(value, str):
            raise ValueError("invalid timestamp")
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        require(dt.tzinfo is not None, "timezone required")
        return dt.astimezone(timezone.utc)
    require(now.tzinfo is not None, "trusted clock required")
    require(receipt.get("action") == "RESET_LAB_DNS_FIXTURE" and
            receipt.get("production_authorized") is False and
            receipt.get("mode") == "DEMO", "invalid LAB receipt")
    require(type(receipt.get("attempt")) is int and receipt["attempt"] == 1,
            "invalid attempt")
    for key in ("tenant_id", "incident_id", "target_id"):
        value = receipt.get(key)
        require(isinstance(value, str) and bool(value) and
                before.get(key) == value == after.get(key), "scope mismatch")
    require(before.get("run_id") == receipt.get("run_id"), "original run mismatch")
    start, end = stamp(receipt.get("started_at")), stamp(receipt.get("completed_at"))
    pre, post = stamp(before.get("observed_at")), stamp(after.get("observed_at"))
    require(pre < start <= end < post <= now, "invalid observation order")
    # Apply the existing five-minute LAB freshness bound on both sides
    # of the action. An old pre-action sample must not prove recovery.
    require((start-pre).total_seconds() <= 300, "stale pre-action observation")
    require((post-end).total_seconds() <= 300 and
            (now-post).total_seconds() <= 300, "stale verification")
    result = verify_dns(before["measurement"], after["measurement"],
                        original_run=before["run_id"], comparison_run=after["run_id"],
                        target_id=receipt["target_id"])
    return {**result, "tenant_id": receipt["tenant_id"],
            "incident_id": receipt["incident_id"], "scope_binding_checked": True}
