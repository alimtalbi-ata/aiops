"""Private server composition with native Core ownership and grant readers.

Requires trusted server-local DB access; never mount Core credentials in the
public GAMMA container. No grant writer, HTTP route, default or automatic right.
"""
from core.v3_e17_lab_ownership import _read, read_tenant
from shared.db import db
from portal.e17_decision_permission import DecisionScope, DecisionGrant
from portal.e17_named_decision import NamedDecision


def read_grant(scope):
    if type(scope) is not DecisionScope:
        return None
    with db() as c:
        c.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        owner = _read(c, scope.incident_id, scope.run_id)
        if owner is None or owner[0] != scope.tenant:
            return None
        row = c.execute(
            "SELECT permission,expires_at,revoked FROM aiops.e17_lab_decision_grants "
            "WHERE run_id=%s AND incident_id=%s AND tenant_id=%s "
            "AND issuer=%s AND audience=%s AND subject=%s "
            "AND resource=%s AND target_id=%s AND action=%s AND context_sha256=%s "
            "AND permission='e17:decide' AND revoked IS FALSE "
            "AND expires_at > extract(epoch FROM clock_timestamp())",
            (scope.run_id, scope.incident_id, scope.tenant,
             scope.issuer, scope.audience, scope.subject, scope.resource,
             scope.target_id, scope.action, scope.context_sha256)).fetchone()
        if row is None:
            return None
        return DecisionGrant(scope, row[0], row[1], row[2])


def compose_named_decision(scoped):
    """Only for the private owner composition, never an exposed GAMMA route."""
    return NamedDecision(scoped, read_tenant, read_grant)


def read_receipt_permission(record):
    """Owner-only native grant readback from a verified stored named receipt.

    This checks a current decision right, not a session or Worker authority.
    It is not a distributed lock with the subsequent target reservation.
    """
    from portal.e17_decision_permission import _valid
    try:
        if (type(record) is not dict or record.get("decision") != "SIMULATE_ONLY"
                or record.get("decision_permission") != "e17:decide"
                or record.get("production_authorized") is not False):
            return False
        actor, action = record["named_actor"], record["lab_action"]
        scope = DecisionScope(actor["issuer"], actor["audience"], actor["subject"],
            actor["tenant"], record["run_id"], record["incident_id"],
            action["resource"], action["target_id"], action["action"],
            record["context_sha256"])
        return _valid(read_grant(scope), scope)
    except Exception:
        return False
