"""Private server-local, read-only E33 permission source. No grant writer."""
from core.v3_n8n_admission import project_admission, read_admission_row
from portal.e33_decision_permission import DecisionGrant, DecisionScope
from shared.db import db


def _tenant(c, incident_id, run_id):
    row = read_admission_row(c, run_id)
    try:
        admission = project_admission(run_id, row)
    except ValueError:
        return None
    if admission["incident_id"] != incident_id:
        return None
    return row[10]["tenant"]


def read_tenant(incident_id, run_id):
    with db() as c:
        c.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        return _tenant(c, incident_id, run_id)


def read_grant(scope):
    if type(scope) is not DecisionScope:
        return None
    with db() as c:
        c.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        if _tenant(c, scope.incident_id, scope.run_id) != scope.tenant:
            return None
        row = c.execute(
            "SELECT permission,expires_at,revoked FROM aiops.e33_lab_decision_grants "
            "WHERE run_id=%s AND incident_id=%s AND tenant_id=%s "
            "AND issuer=%s AND audience=%s AND subject=%s "
            "AND review_id=%s AND target_id=%s AND plan_sha256=%s "
            "AND permission='e33:decide' AND revoked IS FALSE "
            "AND expires_at > extract(epoch FROM clock_timestamp())",
            (scope.run_id, scope.incident_id, scope.tenant, scope.issuer, scope.audience,
             scope.subject, scope.review_id, scope.target_id, scope.plan_sha256),
        ).fetchone()
    return None if row is None else DecisionGrant(scope, row[0], row[1], row[2])
