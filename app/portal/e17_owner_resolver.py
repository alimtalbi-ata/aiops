"""Private adapter from canonical E17 context to exact persisted Run ownership.

A trusted runtime must supply a canonical context snapshot and independently
provisioned ownership index. No session tenant or browser parameter is accepted.
"""
import re

from hitl_demo import DurableApprovalGate
from portal.e17_run_ownership_store import RunOwnershipStore


def owner_bound_context(run_id, *, snapshot, owners):
    """Return a DEMO context only when exact owner and digest stay stable.

    snapshot(run_id) must be server-owned and return (incident_id, run_id,
    lab_action, context_sha256), like ScopedSubmission._context's projection.
    """
    if not callable(snapshot) or type(owners) is not RunOwnershipStore:
        raise ValueError("trusted snapshot and persistent ownership index required")
    first = snapshot(run_id)
    if type(first) is not tuple or len(first) != 4 or first[1] != run_id:
        raise ValueError("invalid canonical context")
    incident, rid, action, digest = first
    if (type(run_id) is not str or type(rid) is not str
            or not re.fullmatch(r"RUN-[A-F0-9]{16}", rid)
            or type(incident) is not str
            or not re.fullmatch(r"INC-CI-INGEST-[a-f0-9]{32}", incident)
            or type(digest) is not str
            or not re.fullmatch(r"[a-f0-9]{64}", digest)
            or type(action) is not dict):
        raise ValueError("invalid canonical context fields")
    # Validate and detach the action before the lookup. A reused mutable
    # snapshot must not hide a change to the target between the two reads.
    action = DurableApprovalGate.action_scope(action)
    tenant = owners.resolve(incident, rid, digest)
    if tenant is None:
        raise ValueError("Run ownership unavailable")
    if snapshot(run_id) != (incident, rid, action, digest):
        raise ValueError("context changed during owner resolution")
    return {"tenant_id": tenant, "run_id": rid, "incident_id": incident,
            "mode": "DEMO", "lab_action": action, "context_sha256": digest}
