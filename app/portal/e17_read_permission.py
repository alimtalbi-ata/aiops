"""Private E17 read permission decision. No HTTP, grant writes or action authority.

The caller supplies the existing trusted owner resolver and a separate store
for explicit dossier read grants. This module does not provision either.
"""
from dataclasses import dataclass, field
from enum import Enum
import time

from portal.e17_identity_binding import _live_session, bind, revalidate

READ_PERMISSION = "e17:read"


class ReadOutcome(Enum):
    DENIED = "DENIED"
    UNAVAILABLE = "UNAVAILABLE"
    ALLOWED = "ALLOWED"


@dataclass(frozen=True)
class ReadScope:
    issuer: str = field(repr=False)
    audience: str = field(repr=False)
    subject: str = field(repr=False)
    tenant: str
    run_id: str
    incident_id: str
    context_sha256: str


@dataclass(frozen=True)
class ReadGrant:
    scope: ReadScope
    permission: str
    expires_at: int
    revoked: bool


def _valid(grant, scope):
    return (
        type(grant) is ReadGrant
        and grant.scope == scope
        and grant.permission == READ_PERMISSION
        and grant.revoked is False
        and type(grant.expires_at) is int
        and int(time.time()) < grant.expires_at
    )


def check_read_permission(request, run_id, resolve_scope, read_grant):
    """Return a private scope or no data. Never authority to request an action.

    The consumer must only project the same server-owned incident and context.
    Checks are not atomic with a later data read; use an owner-bound read or
    revalidate the exact identity, grant and context before returning a dossier.
    """
    binding = bind(request, run_id, resolve_scope)
    if binding is None:
        return ReadOutcome.DENIED, None
    actor = binding._session.identity
    scope = ReadScope(actor.issuer, actor.audience, actor.subject,
                      actor.tenant_id, binding.run_id, binding.incident_id,
                      binding.context_sha256)
    try:
        first = read_grant(scope)
    except Exception:
        return ReadOutcome.UNAVAILABLE, None
    if not _valid(first, scope) or not revalidate(request, binding, resolve_scope):
        return ReadOutcome.DENIED, None
    try:
        second = read_grant(scope)
    except Exception:
        return ReadOutcome.UNAVAILABLE, None
    if (not _valid(second, scope) or second != first
            or _live_session(request) is not binding._session):
        return ReadOutcome.DENIED, None
    return ReadOutcome.ALLOWED, scope
