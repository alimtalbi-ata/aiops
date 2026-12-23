"""LAB-only transactional catalogue replacement; no browser route mounted."""
from portal.keep_connector_permission import Scope
from keep_connector_config import validate_catalog, public_catalog

def replace_authorized(configs, *, scope, session_is_current):
    if type(scope) is not Scope or scope.permission!="keep:configure":
        raise PermissionError("configuration denied")
    tenant=scope.tenant
    checked=validate_catalog(configs,tenant=tenant)
    from shared.db import db
    with db() as c:
        c.execute("SELECT pg_advisory_xact_lock(hashtext(%s),hashtext(%s))",
                  ("keep_connector_lab",tenant))
        row=c.execute(
            "SELECT expires_at,revoked FROM aiops.keep_connector_lab_grants "
            "WHERE tenant_id=%s AND issuer=%s AND audience=%s AND subject=%s AND permission=%s FOR UPDATE",
            (tenant,scope.issuer,scope.audience,scope.subject,scope.permission)).fetchone()
        def allowed():
            now=c.execute("SELECT extract(epoch from clock_timestamp())").fetchone()[0]
            return row is not None and row[1] is False and row[0]>now and session_is_current() is True
        if not allowed():
            raise PermissionError("configuration denied")
        c.execute("DELETE FROM aiops.keep_connector_lab WHERE tenant_id=%s",(tenant,))
        for item in checked:
            c.execute("INSERT INTO aiops.keep_connector_lab(tenant_id,instance_id,provider,secret_ref) VALUES(%s,%s,%s,%s)",
                      (tenant,item["instance"],item["provider"],item["secret_ref"]))
        if not allowed():
            raise PermissionError("configuration denied")
    return public_catalog(checked,tenant=tenant)
