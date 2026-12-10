"""Private Core read adapter. No grant writer, HTTP route or command imports."""
from dataclasses import dataclass

from core.v3_e17_lab_ownership import _read
from portal.e17_read_permission import READ_PERMISSION, ReadGrant, ReadScope
from shared.db import db


@dataclass(frozen=True)
class DossierSummary:
    run_id: str
    incident_id: str
    severity: str


_SELECT = """
SELECT g.expires_at,g.revoked,i.severity
FROM aiops.e17_lab_read_grants g
JOIN aiops.e17_lab_ownership o
  ON (o.run_id,o.incident_id,o.tenant_id)=(g.run_id,g.incident_id,g.tenant_id)
JOIN aiops.runs r ON (r.run_id,r.incident_id)=(o.run_id,o.incident_id)
JOIN aiops.incidents i ON i.incident_id=r.incident_id
WHERE g.run_id=%s AND g.incident_id=%s AND g.tenant_id=%s
  AND g.issuer=%s AND g.audience=%s AND g.subject=%s AND g.context_sha256=%s
  AND g.permission='e17:read' AND g.revoked IS FALSE
  AND g.expires_at > extract(epoch FROM clock_timestamp())
"""


def _snapshot(scope):
    if type(scope) is not ReadScope:
        return None
    with db() as c:
        c.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        owner = _read(c, scope.incident_id, scope.run_id)
        if owner is None or owner[0] != scope.tenant:
            return None
        row = c.execute(
            _SELECT, (scope.run_id, scope.incident_id, scope.tenant,
                      scope.issuer, scope.audience, scope.subject,
                      scope.context_sha256),
        ).fetchone()
        if row is None:
            return None
        expires, revoked, severity = row
        if type(expires) is not int or expires <= 0 or revoked is not False:
            return None
        return expires, severity


def read_grant(scope):
    result = _snapshot(scope)
    return None if result is None else ReadGrant(scope, READ_PERMISSION, result[0], False)


def read_dossier(scope):
    """Re-authorize in same DB snapshot as projection; caller rechecks session/context."""
    result = _snapshot(scope)
    if result is None or result[1] not in ("P1", "P3"):
        return None
    return DossierSummary(scope.run_id, scope.incident_id, result[1])
