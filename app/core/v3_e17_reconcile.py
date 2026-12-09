"""Private E17 reconciliation; inputs must come from live trusted readers.

No HTTP route, archive import, grant, execution or inference. Caller must
acquire the native Temporal proof, independently recomputed Verify and
durable owner readback in the same live LAB. Not an authorization boundary.
"""
from copy import deepcopy
import math
import re
from core.v3_e32_reconcile import require, digest, matches
from core.v3_e17_lab_ownership import _read
from shared.db import db
from shared.domain import transition

RUN=r"RUN-[A-F0-9]{16}"
HASH=r"[a-f0-9]{64}"
UUID=r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}"


def plan(report, native, owner, expected_version):
    """Pure receipt join, not proof acquisition. No historical replay authority."""
    from worker.v3_e17_receipt import validate_receipt
    require(type(expected_version) is int and 1<=expected_version<2**31-4,"invalid version")
    require(report.get("classification")=="SYNTHETIC_GAMMA_E17_VERIFIED_READBACK"
            and report.get("core_business_stages_qualified") is False
            and native.get("classification")=="V3_E17_TEMPORAL_NATIVE_READBACK"
            and owner.get("classification")=="V3_E17_LIVE_OWNER_TERMINAL_READBACK",
            "independent live proofs required")
    w,v=report["worker"],report["verification"]
    a=w["action_receipt"]
    b=a["binding"]
    rid,other=v["original_run_id"],v["comparison_run_id"]
    iid=b["incident_id"]
    validate_receipt(a,{"run_id":rid,"incident_id":iid})
    require(all(matches(x,RUN) for x in (rid,other)) and rid!=other
            and rid==w["run_id"]==native["workflow_id"]==owner["run_id"]
            and owner["incident_id"]==iid
            and w["classification"]=="V3_E17_WORKER_RECEIPT_READBACK"
            and v["classification"]=="SYNTHETIC_LAB_VERIFY"
            and w["core_business_stages_qualified"] is False
            and all(x.get("production_authorized") is False for x in (report,w,v,a,native,owner))
            and all(x.get("operational_decision")=="DENY" for x in (report,w,v,a,owner))
            and v["causality_established"] is False,"foreign reconciliation")
    action_sha=digest(a)
    require(action_sha==w["action_receipt_sha256"]==v["action_receipt_sha256"]==native["action_receipt_sha256"]
            and v["action_receipt_id"]==a["receipt_id"] and owner["action_receipt"]==a,
            "action receipt mismatch")
    require(matches(native["temporal_run_id"],UUID) and native["temporal_run_id"]==owner["temporal_run_id"]
            and native["workflow_type"]=="E17ProductRecoveryWorkflow"
            and native["activity_type"]=="v3_e17_reset_lab_http_delay"
            and type(native["activity_attempt"]) is int and native["activity_attempt"]==1
            and type(w["activities_completed"]) is int and w["activities_completed"]==1
            and native["raw_payload_exported"] is False,"native execution mismatch")
    events=native["events"]
    require(type(events) is list and 5<=len(events)<=64 and len(events)==w["history_events"]==native["history_events"]
            and native["event_projection_sha256"]==digest(events)
            and [e["event_id"] for e in events]==list(range(1,len(events)+1)),"native history mismatch")
    kinds=[e["event_type"] for e in events]
    needed=["EVENT_TYPE_WORKFLOW_EXECUTION_STARTED","EVENT_TYPE_ACTIVITY_TASK_SCHEDULED",
            "EVENT_TYPE_ACTIVITY_TASK_STARTED","EVENT_TYPE_ACTIVITY_TASK_COMPLETED","EVENT_TYPE_WORKFLOW_EXECUTION_COMPLETED"]
    require(all(kinds.count(k)==1 for k in needed) and kinds[0]==needed[0] and kinds[-1]==needed[-1]
            and [kinds.index(k) for k in needed]==sorted(kinds.index(k) for k in needed)
            and all(k in set(needed)|{"EVENT_TYPE_WORKFLOW_TASK_SCHEDULED","EVENT_TYPE_WORKFLOW_TASK_STARTED","EVENT_TYPE_WORKFLOW_TASK_COMPLETED"} for k in kinds),
            "unexpected native history")
    h=owner["hitl"]
    reservation=owner["reservation"]
    require(h["receipt_id"]==b["receipt_id"] and digest(h)==b["receipt_sha256"]
            and h["classification"]=="SYNTHETIC_HITL_DECISION_RECEIPT"
            and h["decision"]=="SIMULATE_ONLY" and h["decision_permission"]=="e17:decide"
            and h["run_id"]==rid and h["incident_id"]==iid and h["lab_action"]==b["lab_action"]
            and h["context_sha256"]==h["evaluated_context_sha256"]==b["context_sha256"]
            and h["production_authorized"] is False and h["executed_on_host"] is False
            and h["operational_decision"]=="DENY"
            and reservation["classification"]=="SYNTHETIC_LAB_RESERVATION"
            and reservation["binding"]==b and reservation["action_authorized"] is False
            and reservation["production_authorized"] is False and reservation["executed_on_host"] is False
            and reservation["operational_decision"]=="DENY"
            and owner["reservation_sha256"]==digest(reservation)
            and owner["journal"]=={"run_id":rid,"receipt_id":b["receipt_id"],
                "receipt_sha256":b["receipt_sha256"],"state":"SUBMITTED"},"durable owner mismatch")
    actor=h["named_actor"]
    require(type(actor) is dict and set(actor)=={"issuer","audience","subject","tenant"}
            and all(type(x) is str and 0<len(x)<=255 for x in actor.values()),"named actor required")
    refs={}
    for run,key in ((rid,"original_evidence"),(other,"comparison_evidence")):
        rows=v[key]
        require(type(rows) is list and 1<=len(rows)<=20 and
                all(type(x) is dict and set(x)=={"evidence_id","payload_hash"}
                    and matches(x["evidence_id"],r"EVD-[A-F0-9]{16}") and matches(x["payload_hash"],HASH) for x in rows)
                and len({x["evidence_id"] for x in rows})==len(rows),"invalid Evidence pins")
        refs[run]=sorted(rows,key=lambda x:x["evidence_id"])
    require(not {x["evidence_id"] for x in refs[rid]} & {x["evidence_id"] for x in refs[other]}
            and digest([iid,rid,refs[rid]])==b["context_sha256"],"context Evidence mismatch")
    m=v["measurements"]
    base,incident,after=(m[k] for k in ("baseline_ms","incident_ms","recovery_ms"))
    require(all(type(x) in (int,float) and math.isfinite(x) and x>0 for x in (base,incident,after))
            and incident>=2*base,"unverified degradation")
    recovered=after<=1.5*base and after<incident
    require(m["within_baseline_tolerance"] is recovered and v["status"]==("RECOVERED" if recovered else "NOT_RECOVERED"),"inconsistent Verify")
    terminal="RESOLVED" if recovered else "BLOCKED"
    transition("CREATED","RUNNING")
    transition("RUNNING",terminal)
    return {"classification":"V3_E17_CORE_RECONCILIATION_RECORDED","run_id":rid,
            "incident_id":iid,"comparison_run_id":other,"tenant":actor["tenant"],
            "expected_version":expected_version,"final_version":expected_version+3,
            "temporal_run_id":native["temporal_run_id"],"temporal_history_sha256":native["event_projection_sha256"],
            "action_receipt_sha256":action_sha,"hitl_receipt_sha256":b["receipt_sha256"],
            "reservation_sha256":owner["reservation_sha256"],"verify_sha256":digest(v),
            "evidence":refs,"component_verdict":v["status"],"status":terminal,
            "reconciliation_only":True,"production_authorized":False,"action_authorized":False,
            "learn_eligible":False,"causality_established":False,"core_business_stages_qualified":False}


def persist(report,native,owner,*,expected_version):
    """Atomic private transaction. Trusted live coordinator only, never HTTP/ZIP."""
    from core.main import apply_run_command, Command, append_event, set_stage
    report,native,owner=deepcopy((report,native,owner))
    p=plan(report,native,owner,expected_version)
    rid,other=p["run_id"],p["comparison_run_id"]
    with db() as c:
        rows=c.execute("SELECT run_id,incident_id,mode,scenario_id,status,version FROM aiops.runs "
                       "WHERE run_id=any(%s) ORDER BY run_id FOR UPDATE",(sorted((rid,other)),)).fetchall()
        require(len(rows)==2,"missing canonical runs")
        states={row[0]:row[1:] for row in rows}
        for run in (rid,other):
            iid,mode,scenario,status,version=states[run]
            owned=_read(c,iid,run)
            require(mode=="DEMO" and scenario=="CI-INGEST" and owned is not None
                    and owned[0]==p["tenant"] and (run!=rid or iid==p["incident_id"])
                    and (run!=other or (status,version)==("CREATED",1)),"canonical owner or comparison changed")
            refs={x["evidence_id"]:x["payload_hash"] for x in p["evidence"][run]}
            ev=c.execute("SELECT evidence_id,source,provenance,payload_hash,payload FROM aiops.evidence "
                         "WHERE provenance->>'run_id'=%s ORDER BY evidence_id FOR SHARE",(run,)).fetchall()
            require(len(ev)==len(refs),"canonical Evidence cardinality changed")
            for eid,source,prov,ph,payload in ev:
                require(eid in refs and source=="v3-synthetic-ingestion" and prov.get("synthetic") is True
                        and prov.get("run_id")==run and payload.get("run_id")==run
                        and payload.get("incident_id")==iid and payload.get("resource")=="NODE-CI-ROOT"
                        and ph==refs[eid]==digest(payload),"canonical Evidence mismatch")
            require(c.execute("SELECT state,decision FROM aiops.gates WHERE run_id=%s AND stage='POLICY' FOR SHARE",(run,)).fetchone()
                    ==("PASS","SIMULATE"),"canonical Policy mismatch")
        # No claim of a distributed atomic snapshot. The current native and
        # owner proof hashes are bound to an atomic canonical DB update.
        key="E17-RECONCILE-"+rid+"-"+digest(p)
        event_key="e17-reconcile:"+key
        old=c.execute("SELECT payload FROM aiops.run_events WHERE run_id=%s AND event_type='E17_OUTCOME_RECONCILED'",(rid,)).fetchall()
        status,version=states[rid][-2:]
        if old:
            require(old==[(p,)] and (status,version)==(p["status"],p["final_version"]),"conflicting reconciliation")
            return {**p,"idempotent":True}
        require((status,version)==("CREATED",expected_version),"stale canonical Run")
        started=apply_run_command(c,rid,Command(expected_version=expected_version,idempotency_key=key+":start",command="START"))
        require(started=={"run_id":rid,"status":"RUNNING","version":expected_version+1},"start receipt mismatch")
        stage="PASS" if p["status"]=="RESOLVED" else "BLOCKED"
        _,_,existing=append_event(c,rid,"RECONCILE","E17_OUTCOME_RECONCILED",stage,
            [x["evidence_id"] for x in p["evidence"][rid]],decision=p["component_verdict"],payload=p,event_key=event_key)
        require(not existing,"unexpected existing event")
        c.execute("UPDATE aiops.runs SET version=%s WHERE run_id=%s",(expected_version+2,rid))
        set_stage(c,rid,"RECONCILE",stage,attempt=1)
        final=apply_run_command(c,rid,Command(expected_version=expected_version+2,idempotency_key=key+":finish",
                                command="RESOLVE" if stage=="PASS" else "BLOCK"))
        require(final=={"run_id":rid,"status":p["status"],"version":p["final_version"]},"terminal receipt mismatch")
        return {**p,"idempotent":False}
