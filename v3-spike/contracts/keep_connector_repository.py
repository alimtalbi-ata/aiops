"""Private LAB repository; trusted tenant supplied by server, no HTTP authority."""
from keep_connector_config import validate_catalog, public_catalog

def replace_catalog(configs, *, tenant):
    from shared.db import db
    checked=validate_catalog(configs,tenant=tenant)
    with db() as c:
        c.execute("SELECT pg_advisory_xact_lock(hashtext(%s),hashtext(%s))",
                  ("keep_connector_lab",tenant))
        c.execute("DELETE FROM aiops.keep_connector_lab WHERE tenant_id=%s",(tenant,))
        for item in checked:
            c.execute("INSERT INTO aiops.keep_connector_lab(tenant_id,instance_id,provider,secret_ref) VALUES(%s,%s,%s,%s)",
                      (tenant,item["instance"],item["provider"],item["secret_ref"]))
    return public_catalog(checked,tenant=tenant)

def read_catalog(*, tenant):
    from shared.db import db
    validate_catalog([],tenant=tenant)
    with db() as c:
        c.execute("SET TRANSACTION READ ONLY")
        rows=c.execute("SELECT instance_id,provider,secret_ref FROM aiops.keep_connector_lab WHERE tenant_id=%s ORDER BY instance_id LIMIT 101",(tenant,)).fetchall()
    return public_catalog([dict(tenant=tenant,instance=i,provider=p,secret_ref=s,enabled=False)
                           for i,p,s in rows],tenant=tenant)
