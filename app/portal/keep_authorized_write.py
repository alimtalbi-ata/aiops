"""LAB-only transactional catalogue replacement; no browser route mounted."""
from portal.keep_connector_permission import Scope
from keep_connector_config import validate_catalog, public_catalog

def catalogue_revision(catalogue):
    import hashlib, json
    return hashlib.sha256(json.dumps(catalogue,sort_keys=True,separators=(",",":"),ensure_ascii=True).encode()).hexdigest()

class CatalogueConflict(ValueError):
    pass

def replace_authorized(configs, *, scope, session_is_current, expected_revision=None):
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
        if expected_revision is not None:
            rows=c.execute("SELECT instance_id,provider,secret_ref FROM aiops.keep_connector_lab WHERE tenant_id=%s ORDER BY instance_id LIMIT 101",(tenant,)).fetchall()
            current=public_catalog([dict(tenant=tenant,instance=r[0],provider=r[1],secret_ref=r[2],enabled=False) for r in rows],tenant=tenant)
            if catalogue_revision(current)!=expected_revision:
                raise CatalogueConflict("catalogue changed")
        c.execute("DELETE FROM aiops.keep_connector_lab WHERE tenant_id=%s",(tenant,))
        for item in checked:
            c.execute("INSERT INTO aiops.keep_connector_lab(tenant_id,instance_id,provider,secret_ref) VALUES(%s,%s,%s,%s)",
                      (tenant,item["instance"],item["provider"],item["secret_ref"]))
        if not allowed():
            raise PermissionError("configuration denied")
    return public_catalog(checked,tenant=tenant)
