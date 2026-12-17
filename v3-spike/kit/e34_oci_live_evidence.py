"""Read-only E34 OCI Core/Evidence probe; no synthetic report or remediation claim.

This module runs *inside* the GAMMA container, using the existing authenticated
Core relay and bounded Evidence relay. It never grants E34 PASS on its own.
"""
import re
import sys
sys.path.insert(0, "/lab/vertical")
from core_read import read_run
from bounded_http_transport import get_ingestion_evidence

RUN = re.compile(r"RUN-[A-F0-9]{16}\Z")
EVD = re.compile(r"EVD-[A-F0-9]{16}\Z")
SOURCE = "novashop-s3-live-preaction"
ROLES = {"BASELINE", "FAULT", "REFRESH"}


def read_live(run_id, token, *, core_port=18110, evidence_port=18112):
    if type(run_id) is not str or not RUN.fullmatch(run_id):
        raise ValueError("invalid E34 Run")
    core = read_run(core_port, token, run_id, include_ingestion_scenario=True)
    if core["production_authorized"] is not False or core["policy"] != "DENY":
        raise ValueError("Core admission is not denied")
    response = get_ingestion_evidence(evidence_port, run_id)
    rows = response.get("items")
    if type(rows) is not list or len(rows) != 3:
        raise ValueError("three live Evidence required")
    evidence = {}
    incident = core["run"]["incident_id"]
    for row in rows:
        if type(row) is not dict or row.get("source") != SOURCE or row.get("run_id", run_id) != run_id:
            raise ValueError("foreign Evidence source")
        payload = row.get("payload")
        if type(payload) is not dict or payload.get("run_id") != run_id or payload.get("incident_id") != incident:
            raise ValueError("foreign Evidence payload")
        role = payload.get("observation_role")
        eid = row.get("evidence_id")
        if (role not in ROLES or role in evidence or type(eid) is not str
                or not EVD.fullmatch(eid) or row.get("provenance") != {"synthetic": True, "run_id": run_id}):
            raise ValueError("unqualified Evidence")
        evidence[role] = eid
    if set(evidence) != ROLES or len(set(evidence.values())) != 3:
        raise ValueError("missing E34 observation role")
    return {"classification": "E34_OCI_LIVE_CORE_EVIDENCE",
            "run_id": run_id, "evidence_ids": evidence,
            "core_authenticated": True, "evidence_live_readback": True,
            "e34_full_report_verified": False, "worker_temporal_verified": False,
            "production_authorized": False, "operational_decision": "DENY"}


if __name__ == "__main__":
    raise SystemExit("Library-only OCI readback; use an authenticated GAMMA integration")
