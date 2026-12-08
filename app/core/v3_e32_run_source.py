"""Private, read-only Core input for the E32 server composition.

This is not a route, an authority, a tenant ACL or a receipt source. The
composition root still owns the trusted installation and receipt provenance.
"""
from dataclasses import dataclass

from core.v3_e32_reconcile import matches, require
from core.v3_e32_select import canonical_batch

_RUN = r"RUN-[A-F0-9]{16}"
_INCIDENT = r"INC-CI-INGEST-[a-f0-9]{32}"
_READ = """
    SELECT r.run_id, r.incident_id, r.mode, r.scenario_id, r.status, r.version,
           i.source, i.synthetic, i.payload
    FROM aiops.runs AS r
    INNER JOIN aiops.incidents AS i ON i.incident_id = r.incident_id
    WHERE r.run_id = %s AND i.incident_id = %s
"""


@dataclass(frozen=True)
class CanonicalRun:
    run_id: str
    incident_id: str
    version: int
    batch_sha256: str

    def run_fields(self):
        return {"run_id": self.run_id, "incident_id": self.incident_id,
                "mode": "DEMO", "scenario_id": "CI-INGEST",
                "status": "CREATED", "version": self.version}

    def incident_payload(self):
        return {"classification": "SYNTHETIC_INGESTION",
                "batch_sha256": self.batch_sha256}


def _new_connection():
    from shared.db import db
    return db()


def read_canonical_run(run_id, incident_id):
    """Acquire one current DEMO Run/incident pair on Core's own database.

    The expected incident comes from the authenticated server job context,
    not from a browser or uploaded receipt. Capturing the two rows in one
    statement is not a reservation: the writer must recheck under lock.
    Only pre-reconciliation CREATED is in scope; this never performs retry.
    """
    require(matches(run_id, _RUN) and matches(incident_id, _INCIDENT),
            "invalid E32 Run or incident")
    with _new_connection() as conn:
        conn.execute("SET TRANSACTION READ ONLY")
        row = conn.execute(_READ, (run_id, incident_id)).fetchone()
        require(type(row) is tuple and len(row) == 9, "no native E32 Run/incident")
        rid, iid, mode, scenario, status, version, source, synthetic, payload = row
        require(rid == run_id and iid == incident_id and mode == "DEMO"
                and scenario == "CI-INGEST" and status == "CREATED"
                and type(version) is int and 1 <= version < 2**31 - 3,
                "not a current E32 DEMO Run/incident")
        batch = canonical_batch(source, synthetic, payload)
    return CanonicalRun(rid, iid, version, batch)
