"""Private permission preflight; no HTTP route or implicit OIDC role grant."""
from dataclasses import dataclass
import time
from portal.oidc_session import _session_from_cookie

@dataclass(frozen=True)
class Scope:
    issuer: str
    audience: str
    subject: str
    tenant: str
    permission: str

@dataclass(frozen=True)
class Grant:
    scope: Scope
    expires_at: int
    revoked: bool

def check_permission(request, *, operation, read_grant):
    if operation not in ("read","validate","replace"):
        return None
    try:
        session=_session_from_cookie(request)
        if session is None:
            return None
        actor=session.identity
        scope=Scope(actor.issuer,actor.audience,actor.subject,actor.tenant_id,
                    "keep:read" if operation=="read" else "keep:configure")
        first=read_grant(scope)
        def valid(grant):
            return (type(grant) is Grant and grant.scope==scope
                    and grant.revoked is False and type(grant.expires_at) is int
                    and int(time.time())<grant.expires_at)
        if not valid(first) or _session_from_cookie(request) is not session:
            return None
        second=read_grant(scope)
        if not valid(second) or second!=first or _session_from_cookie(request) is not session:
            return None
        return scope
    except Exception:
        return None
