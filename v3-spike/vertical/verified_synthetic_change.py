"""Candidate persistence of an already verified E17 synthetic action.

Internal only. Trusted readers must be server-owned; no caller JSON or
event-message-only authority. Never acts on a host, issues a command, or
commits the caller's PostgreSQL transaction.
"""
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
import re
from e17_readback import project_recovery
from recovery_verify import digest, stamp

RUN = r"RUN-[A-F0-9]{16}"
EVD = r"EVD-[A-F0-9]{16}"


def prepare(*, read_context, read_receipt, original_run_id, comparison_run_id):
    report = project_recovery(read_context=read_context, read_receipt=read_receipt,
                              original_run_id=original_run_id, comparison_run_id=comparison_run_id)
    worker = deepcopy(report["worker"])
    verify = deepcopy(report["verification"])
    # The Worker projection is a distinct authenticated authority. A stable
    # hash of the first response alone would not demonstrate stable readback.
    if deepcopy(read_receipt(original_run_id)) != worker:
        raise ValueError("Worker receipt changed during change projection")
    action = worker["action_receipt"]
    receipt_id = action["receipt_id"]
    if (verify["classification"] != "SYNTHETIC_LAB_VERIFY"
            or verify["status"] not in ("RECOVERED", "NOT_RECOVERED")
            or verify["causality_established"] is not False
            or verify["production_authorized"] is not False
            or verify["operational_decision"] != "DENY"
            or verify["action_receipt_id"] != receipt_id
            or verify["action_receipt_sha256"] != digest(action)):
        raise ValueError("unverified simulation disposition")
    completed = stamp(action["completed_at"]).replace(tzinfo=timezone.utc)
    payload = {"classification":"V3_VERIFIED_SYNTHETIC_CHANGE",
               "original_run_id":original_run_id,"comparison_run_id":comparison_run_id,
               "worker":worker,"verification":verify,
               "state_semantics":"SIMULATED_ACTION_COMPLETED_NOT_BUSINESS_RECOVERY",
               "executed_on_host":False,"production_authorized":False,
               "operational_decision":"DENY","causality_established":False}
    payload["record_sha256"] = digest(payload)
    change_id = "CHG-" + hashlib.sha256(("V3-E17:"+receipt_id).encode()).hexdigest()[:32]
    return (change_id,receipt_id,"Synthetic E17 lab delay reset","COMPLETED",None,completed,
            "internal-e17-simulation",[action["binding"]["lab_action"]["resource"]],True,payload)


def _assert_database_evidence(c, rid, iid, refs):
    expected = {r["evidence_id"]:r["payload_hash"] for r in refs}
    if (not 1<=len(expected)==len(refs)<=20
            or any(not re.fullmatch(EVD,e) or not re.fullmatch(r"[a-f0-9]{64}",h)
                   for e,h in expected.items())):
        raise ValueError("invalid bounded change evidence references")
    rows = c.execute("select evidence_id,source,provenance,payload,payload_hash "
                     "from aiops.evidence where evidence_id=any(%s)",(sorted(expected),)).fetchall()
    if len(rows)!=len(expected):
        raise ValueError("missing change evidence")
    for eid,source,provenance,document,sha in rows:
        if (source!="v3-synthetic-ingestion" or provenance.get("synthetic") is not True
                or provenance.get("run_id")!=rid or document.get("run_id")!=rid
                or document.get("incident_id")!=iid
                or sha!=expected.get(eid) or digest(document)!=sha):
            raise ValueError("unverified change evidence")


def record(c, *, read_context, read_receipt, original_run_id, comparison_run_id):
    """Prepare and persist under caller-owned transaction and savepoint.

    Neither the readback verifier nor this writer claims atomicity across
    Temporal and PostgreSQL. Replaying a receipt reads the same row only.
    """
    ids = (original_run_id,comparison_run_id)
    if (any(not isinstance(r,str) or not re.fullmatch(RUN,r) for r in ids)
            or ids[0]==ids[1]):
        raise ValueError("distinct selected runs required")
    with c.transaction():
        runs=c.execute("select r.run_id,r.incident_id from aiops.runs r join aiops.incidents i "
                       "on i.incident_id=r.incident_id where r.run_id=any(%s) and r.mode='DEMO' "
                       "and r.scenario_id='CI-INGEST' and i.synthetic=true "
                       "and i.source='v3-synthetic-ingestion' order by r.run_id for update of r",
                       (sorted(ids),)).fetchall()
        mapping=dict(runs)
        if set(mapping)!=set(ids) or len(set(mapping.values()))!=2:
            raise ValueError("unverified change run pair")
        row=prepare(read_context=read_context,read_receipt=read_receipt,
                    original_run_id=ids[0],comparison_run_id=ids[1])
        payload=row[9]
        verify=payload["verification"]
        if payload["worker"]["action_receipt"]["binding"]["incident_id"]!=mapping[ids[0]]:
            raise ValueError("change incident mismatch")
        for rid,key in zip(ids,("original_evidence","comparison_evidence")):
            _assert_database_evidence(c,rid,mapping[rid],verify[key])
        query=("select change_id,external_id,title,state,started_at,completed_at,actor,affected_nodes,synthetic,payload "
               "from aiops.changes where change_id=%s or external_id=%s limit 2")
        existing=c.execute(query,row[:2]).fetchall()
        if existing:
            if len(existing)!=1 or tuple(existing[0][:9])!=row[:9] or digest(existing[0][9])!=digest(payload):
                raise ValueError("synthetic change replay mismatch")
            return deepcopy(payload)
        c.execute("insert into aiops.changes(change_id,external_id,title,state,started_at,completed_at,actor,affected_nodes,synthetic,payload) "
                  "values(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                  (*row[:7],json.dumps(row[7]),row[8],json.dumps(payload,sort_keys=True,separators=(",",":"))))
        saved=c.execute(query,row[:2]).fetchall()
        if len(saved)!=1 or tuple(saved[0][:9])!=row[:9] or digest(saved[0][9])!=digest(payload):
            raise ValueError("synthetic change readback mismatch")
        return deepcopy(payload)
