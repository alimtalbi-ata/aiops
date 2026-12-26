"""Private E17 read permission decision. No HTTP, grant writes or action authority.

The caller supplies the existing trusted owner resolver and a separate store
for explicit dossier read grants. This module does not provision either.
"""
import time

from portal.e17_identity_binding import _live_session, bind, revalidate
from portal.e17_read_scope import READ_PERMISSION, ReadOutcome, ReadScope, ReadGrant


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
