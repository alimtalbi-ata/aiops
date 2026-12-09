"""Private E17 decision-permission preflight; never a remediation grant.

The deployment supplies an independent, server-owned permission reader.
No rights are inferred from OIDC roles, tenant equality, or browser fields.
No HITL write, Policy call, Worker dispatch or HTTP route exists here.
"""
from dataclasses import dataclass, field
import time

from portal.e17_identity_binding import bind, revalidate, _live_session


@dataclass(frozen=True)
class DecisionScope:
    issuer: str = field(repr=False)
    audience: str = field(repr=False)
    subject: str = field(repr=False)
    tenant: str
    run_id: str
    incident_id: str
    resource: str
    target_id: str
    action: str
    context_sha256: str


@dataclass(frozen=True)
class DecisionGrant:
    scope: DecisionScope
    permission: str
    expires_at: int
    revoked: bool


def _valid(grant, scope):
    return (type(grant) is DecisionGrant and grant.scope == scope
            and grant.permission == "e17:decide"
            and grant.revoked is False and type(grant.expires_at) is int
            and int(time.time()) < grant.expires_at)


def check_decision_permission(request, run_id, resolve_scope, read_grant):
    """Return a private scope only when identity, ownership and grant agree.

    read_grant(scope) must be backed by trusted server policy, not request data.
    Rechecking here is not atomic with a later HITL write. The consumer must
    bind the named decision and repeat authorization at consumption. Existing
    target-side admission, Policy and one-attempt reservation remain mandatory.
    """
    try:
        binding = bind(request, run_id, resolve_scope)
        if binding is None:
            return None
        actor = binding._session.identity
        scope = DecisionScope(actor.issuer, actor.audience, actor.subject,
                              actor.tenant_id, binding.run_id, binding.incident_id,
                              binding.resource, binding.target_id, binding.action,
                              binding.context_sha256)
        first = read_grant(scope)
        if not _valid(first, scope):
            return None
        if not revalidate(request, binding, resolve_scope):
            return None
        second = read_grant(scope)
        if (not _valid(second, scope) or second != first
                or _live_session(request) is not binding._session):
            return None
        return scope
    except Exception:
        return None
