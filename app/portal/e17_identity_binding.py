"""Bind a live server OIDC session to a server-resolved E17 LAB context.

Identity binding only: this module cannot authorize a command or mutate HITL.
The resolver is supplied by the private runtime, never by browser data.
"""
from dataclasses import dataclass, field
import re
import time

from portal.oidc_identity import PortalActorContext
from portal.oidc_session import _session_from_cookie
from hitl_demo import DurableApprovalGate
from e17_scoped_submission import ScopedSubmission


@dataclass(frozen=True)
class E17IdentityBinding:
    run_id: str
    incident_id: str
    resource: str
    target_id: str
    action: str
    context_sha256: str
    _session: object = field(repr=False, compare=False)


def _live_session(request):
    session = _session_from_cookie(request)
    now = int(time.time())
    if (session is None or type(session.identity) is not PortalActorContext
            or not session.identity.subject or not session.identity.roles
            or session.identity.tenant_acl_qualified is not False
            or not now < min(session.expires, session.identity.expires_at)):
        return None
    return session


def bind(request, run_id, resolve_scope):
    """Return private context or None. Never treat this as ACL or approval."""
    try:
        session = _live_session(request)
        if session is None or type(run_id) is not str or not re.fullmatch(r"RUN-[A-F0-9]{16}", run_id):
            return None
        context = resolve_scope(run_id)
        if (type(context) is not dict or set(context) !=
                {"tenant_id", "run_id", "incident_id", "mode", "lab_action", "context_sha256"}
                or context["mode"] != "DEMO" or context["run_id"] != run_id
                or context["tenant_id"] != session.identity.tenant_id
                or type(context["context_sha256"]) is not str
                or not re.fullmatch(r"[a-f0-9]{64}", context["context_sha256"])
                or type(context["incident_id"]) is not str
                or not re.fullmatch(r"INC-CI-INGEST-[a-f0-9]{32}", context["incident_id"])):
            return None
        scope = DurableApprovalGate.action_scope(context["lab_action"])
        if scope is None or _live_session(request) is not session:
            return None
        return E17IdentityBinding(run_id, context["incident_id"], scope["resource"],
                                  scope["target_id"], scope["action"], context["context_sha256"], session)
    except Exception:
        return None


def revalidate(request, binding, resolve_scope):
    """Re-read session and context before a separate authorization consumer.

    This is not atomic with later action execution. The target must still
    enforce its independent Policy/HITL admission and one-attempt fence.
    """
    if type(binding) is not E17IdentityBinding:
        return False
    current = bind(request, binding.run_id, resolve_scope)
    return (current is not None and current._session is binding._session
            and current == binding)


def scoped_resolver(scoped, resolve_tenant):
    """Reuse the scoped E17 owner's read-only context and canonical digest.

    resolve_tenant(incident_id, run_id) must be an independently configured
    authoritative ownership lookup. Legacy Core readback is not such a
    lookup. No tenant from OIDC, headers or a default tenant is accepted.
    """
    if type(scoped) is not ScopedSubmission or not callable(resolve_tenant):
        raise ValueError("private E17 context and ownership resolver required")

    def snapshot(run_id):
        args, scope, digest = scoped._context(run_id, check_policy=False)
        return args[0], args[1], scope, digest

    def resolve(run_id):
        incident, rid, scope, digest = snapshot(run_id)
        tenant = resolve_tenant(incident, rid)
        if type(tenant) is not str or not tenant or len(tenant) > 128:
            raise ValueError("unknown tenant ownership")
        if snapshot(run_id) != (incident, rid, scope, digest):
            raise ValueError("context changed during tenant lookup")
        return {"tenant_id": tenant, "run_id": rid, "incident_id": incident,
                "mode": "DEMO", "lab_action": scope, "context_sha256": digest}
    return resolve


def persisted_owner_resolver(scoped, owners):
    """Bind the actual ScopedSubmission snapshot to exact persisted ownership.

    Private LAB composition only. The caller must provision ownership through
    an independent trusted ingestion path; this adapter never writes ownership.
    """
    from portal.e17_owner_resolver import owner_bound_context
    from portal.e17_run_ownership_store import RunOwnershipStore

    if type(scoped) is not ScopedSubmission or type(owners) is not RunOwnershipStore:
        raise ValueError("canonical E17 submission and exact ownership store required")

    def snapshot(run_id):
        args, scope, digest = scoped._context(run_id, check_policy=False)
        return args[0], args[1], scope, digest

    def resolve(run_id):
        return owner_bound_context(run_id, snapshot=snapshot, owners=owners)

    return resolve
