"""Private Core provisioning and readback for new, owned E17 LAB episodes.

No HTTP route, default tenant, historical assignment or decision authority.
Only the trusted server composition may choose the tenant and call provision.
"""
import json
import re
from shared.db import db
from core.v3_e32_select import canonical_batch

_TENANT = r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}"
_RUN = r"RUN-[A-F0-9]{16}"
_INCIDENT = r"INC-CI-INGEST-[a-f0-9]{32}"
_BATCH = r"[a-f0-9]{64}"

_READ = """
SELECT o.tenant_id,o.batch_sha256,r.run_id,r.incident_id,r.mode,r.scenario_id,
       i.source,i.synthetic,i.payload
FROM aiops.e17_lab_ownership o
JOIN aiops.runs r ON r.run_id=o.run_id AND r.incident_id=o.incident_id
JOIN aiops.incidents i ON i.incident_id=o.incident_id
WHERE o.incident_id=%s AND o.run_id=%s
"""


def _matches(value, pattern):
    return type(value) is str and re.fullmatch(pattern, value) is not None


def _read(c, incident_id, run_id):
    row = c.execute(_READ, (incident_id, run_id)).fetchone()
    if row is None:
        return None
    tenant, batch, rid, iid, mode, scenario, source, synthetic, payload = row
    if (not _matches(tenant, _TENANT) or not _matches(batch, _BATCH)
            or rid != run_id or iid != incident_id or mode != "DEMO"
            or scenario != "CI-INGEST" or iid != "INC-CI-INGEST-" + batch[:32]
            or canonical_batch(source, synthetic, payload) != batch):
        raise ValueError("unverified E17 ownership")
    return tenant, batch


def read_tenant(incident_id, run_id):
    """Independent Core-side read; absence/error is not a tenant."""
    if not _matches(incident_id, _INCIDENT) or not _matches(run_id, _RUN):
        raise ValueError("invalid E17 identity")
    with db() as c:
        c.execute("SET TRANSACTION READ ONLY")
        owner = _read(c, incident_id, run_id)
        return None if owner is None else owner[0]


def provision(*, tenant, batch_sha256, severity):
    """Create incident, Run and owner atomically; private LAB composition only.

    The caller must independently verify the LAB configuration and ingestion
    digest. No tenant is accepted from a session or request. No Policy call.
    """
    from core.main import RunIn, _create_run
    if (not _matches(tenant, _TENANT) or not _matches(batch_sha256, _BATCH)
            or severity not in ("P1", "P3")):
        raise ValueError("invalid E17 provisioning")
    external = "CI-INGEST-" + batch_sha256[:32]
    iid = "INC-" + external
    key = "v3-ingest-" + batch_sha256
    payload = {"classification": "SYNTHETIC_INGESTION", "batch_sha256": batch_sha256}
    with db() as c:
        fresh = c.execute(
            "INSERT INTO aiops.incidents(incident_id,external_id,title,severity,state,opened_at,source,synthetic,payload) "
            "VALUES(%s,%s,'Synthetic correlated incident',%s,'OPEN',now(),'v3-synthetic-ingestion',true,%s) "
            "ON CONFLICT DO NOTHING RETURNING incident_id",
            (iid, external, severity, json.dumps(payload))).fetchone()
        if fresh is None:
            # Existing legacy incidents can never acquire ownership by replay.
            old = c.execute("SELECT run_id FROM aiops.e17_lab_ownership WHERE incident_id=%s",
                            (iid,)).fetchone()
            if old is None or _read(c, iid, old[0]) != (tenant, batch_sha256):
                raise ValueError("existing incident is unowned or foreign")
            exact = c.execute("SELECT idempotency_key FROM aiops.runs WHERE run_id=%s",
                              (old[0],)).fetchone()
            if exact != (key,):
                raise ValueError("foreign E17 idempotency")
            return old[0]
        if c.execute("SELECT 1 FROM aiops.runs WHERE idempotency_key=%s OR incident_id=%s",
                     (key, iid)).fetchone() is not None:
            raise ValueError("existing Run cannot acquire ownership")
        run = _create_run(c, RunIn(mode="DEMO", scenario_id="CI-INGEST",
                                   incident_id=iid, idempotency_key=key))
        rid = run["run_id"]
        if not _matches(rid, _RUN):
            raise ValueError("invalid new Run")
        c.execute("INSERT INTO aiops.e17_lab_ownership(incident_id,run_id,tenant_id,batch_sha256) VALUES(%s,%s,%s,%s)",
                  (iid, rid, tenant, batch_sha256))
        if _read(c, iid, rid) != (tenant, batch_sha256):
            raise ValueError("ownership verification failed")
        return rid
