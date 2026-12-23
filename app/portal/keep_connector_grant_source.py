"""Read-only LAB grant source; never provisions grants."""
from portal.keep_connector_permission import Scope, Grant

def read_grant(scope):
    if type(scope) is not Scope:
        raise ValueError("invalid scope")
    from shared.db import db
    with db() as c:
        c.execute("SET TRANSACTION READ ONLY")
        row=c.execute(
            "SELECT expires_at,revoked FROM aiops.keep_connector_lab_grants "
            "WHERE tenant_id=%s AND issuer=%s AND audience=%s AND subject=%s AND permission=%s",
            (scope.tenant,scope.issuer,scope.audience,scope.subject,scope.permission)).fetchone()
    return None if row is None else Grant(scope,row[0],row[1])
