"""Read the E34 terminal result written by the signed Core (hosted LAB only).

This is a postcondition check, not a way to invoke a transition. It must be
called on the live admitted installation, immediately after the transaction.
"""
from core.v3_novashop_s3_reconcile import SOURCE, _original_from_rows
from shared.novashop_s3_contract import digest, match, require


def _read_terminal(conn, recorded, *, admit_database, confirm_runtime):
    require(conn.autocommit is True and type(recorded) is dict
            and recorded.get("classification")=="NOVASHOP_E34_PRIVATE_CLOSURE_RECORDED"
            and recorded.get("core_write_performed") is True
            and recorded.get("action_authorized") is False
            and recorded.get("production_authorized") is False
            and type(recorded.get("idempotent")) is bool
            and callable(admit_database) and callable(confirm_runtime))
    rid,iid=recorded.get("run_id"),recorded.get("incident_id")
    bound,key=recorded.get("installation_sha256"),recorded.get("idempotency_key")
    before,final=recorded.get("expected_version"),recorded.get("final_version")
    terminal=recorded.get("terminal_status")
    require(match(rid,r"RUN-[A-F0-9]{16}") and match(iid,r"INC-CI-INGEST-[a-f0-9]{32}")
            and match(bound,r"[a-f0-9]{64}") and match(key,r"E34-RECONCILE-[a-f0-9]{64}")
            and type(before) is int and 1<=before<2**31-2
            and type(final) is int and final==before+2 and terminal in ("RESOLVED","BLOCKED")
            and confirm_runtime()==bound)
    terminal_key="e34-closure:"+key.removeprefix("E34-RECONCILE-")
    start_key=terminal_key+":start"
    with conn.transaction():
        conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        require(admit_database(conn) is True)
        row=conn.execute(
            "SELECT incident_id,mode,scenario_id,status,version FROM aiops.runs WHERE run_id=%s",
            (rid,)).fetchone()
        require(row==(iid,"DEMO","CI-INGEST",terminal,final))
        rows=conn.execute(
            """SELECT evidence_id,external_id,provenance,payload_hash,payload
               FROM aiops.evidence WHERE source=%s AND provenance->>'run_id'=%s
               ORDER BY evidence_id LIMIT 4""",(SOURCE,rid)).fetchall()
        original=_original_from_rows(rows,rid,iid,dict(run_id=rid,incident_id=iid,
                                 mode="DEMO",scenario_id="CI-INGEST",status="CREATED"))
        require(digest(original["evidence"])==recorded["original_evidence_sha256"])
        eids=[entry["evidence_id"] for entry in original["evidence"]]
        events=conn.execute(
            """SELECT sequence,stage,event_type,status,evidence_ids,payload,event_key
               FROM aiops.run_events
               WHERE run_id=%s AND (event_key IN (%s,%s) OR event_type='E34_TERMINAL_RECONCILED')
               ORDER BY sequence LIMIT 3""",(rid,start_key,terminal_key)).fetchall()
        require(len(events)==2 and type(events[0][0]) is int and type(events[1][0]) is int
                and events[1][0]==events[0][0]+1)
        payload={k:v for k,v in recorded.items() if k!="idempotent"}
        require(events[0][1:]==("RUN","STATE_TRANSITION","RUNNING",eids,{"scope":"E34_QA"},start_key)
                and events[1][1:]==("RECONCILE","E34_TERMINAL_RECONCILED",terminal,eids,payload,terminal_key))
    require(confirm_runtime()==bound)
    return dict(classification="NOVASHOP_E34_TERMINAL_READBACK_ONLY",result="PASS",run_id=rid,
                incident_id=iid,terminal_status=terminal,version=final,installation_sha256=bound,
                terminal_event_sha256=digest(payload),readback_write_performed=False,
                action_authorized=False,production_authorized=False)
