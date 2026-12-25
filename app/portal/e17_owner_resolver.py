"""Private adapter from canonical E17 context to exact persisted Run ownership.

A trusted runtime must supply a canonical context snapshot and independently
provisioned ownership index. No session tenant or browser parameter is accepted.
"""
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
    tenant = owners.resolve(incident, rid, digest)
    if tenant is None:
        raise ValueError("Run ownership unavailable")
    if snapshot(run_id) != first:
        raise ValueError("context changed during owner resolution")
    return {"tenant_id": tenant, "run_id": rid, "incident_id": incident,
            "mode": "DEMO", "lab_action": action, "context_sha256": digest}
