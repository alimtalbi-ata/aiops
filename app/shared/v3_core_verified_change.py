"""Core-owned, synthetic-only persistence of a verified E17 action readback.

No action execution. The only caller inputs are two DEMO run identities.
The Worker receipt and all Evidence are obtained from trusted server readers.
"""
from datetime import datetime, timezone
import hashlib
import json
import re
from shared.v3_measured_observations import canonical, project, persist

RUN=r"RUN-[A-F0-9]{16}"
HEX=r"[a-f0-9]{64}"
SCOPE=("NODE-CI-ROOT","NODE-CI-ENT-ASSET-PAR","NODE-CI-ENT-APP-PAY")


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def require(ok):
    if not ok:
        raise ValueError("unverified E17 change")


def timestamp(value):
    dt=datetime.strptime(value,"%Y-%m-%dT%H:%M:%SZ")
    require(dt.strftime("%Y-%m-%dT%H:%M:%SZ")==value)
    return dt.replace(tzinfo=timezone.utc)


def snapshot(c,rid,run,verify_gate):
    gate=c.execute("select evidence_ids from aiops.gates where run_id=%s and stage='POLICY'",(rid,)).fetchone()
    require(gate is not None)
    # Existing verified replay only; no new Policy invocation or write.
    receipt=verify_gate(c,rid,run,{"stage":"POLICY","evidence_ids":gate[0]})
    refs=receipt["evidence_sha256"]
    rows=c.execute("select evidence_id,source,provenance,payload,payload_hash from aiops.evidence "
                   "where provenance->>'run_id'=%s order by evidence_id limit 21",(rid,)).fetchall()
    require(1<=len(rows)==len(refs)<=20 and {r[0]:r[4] for r in rows}==refs)
    signals={}
    for eid,origin,prov,doc,sha in rows:
        sig=doc["signal"]
        ent=sig["enterprise"]
        event=sig["event_id"]
        require(origin=="v3-synthetic-ingestion" and prov.get("synthetic") is True
                and prov.get("run_id")==rid and doc.get("run_id")==rid
                and doc.get("incident_id")==run[2] and digest(doc)==sha
                and (doc.get("resource"),ent.get("asset_id"),ent.get("application_id"))==SCOPE
                and isinstance(event,str) and event not in signals)
        timestamp(ent["occurred_at"])
        signals[event]=sig
    observations=project(rid,run[2],rows)
    persist(c,observations,replay=True)
    phases={r[8]["phase"]:r for r in observations}
    require(len(phases)==len(observations))
    return {"signals":signals,"phases":phases,"refs":[{"evidence_id":e,"payload_hash":refs[e]} for e in sorted(refs)]}


def record(c,original,comparison,*,read_worker,verify_gate):
    require(all(isinstance(x,str) and re.fullmatch(RUN,x) for x in (original,comparison)) and original!=comparison)
    with c.transaction():
        rows=c.execute("select r.run_id,r.mode,r.scenario_id,r.incident_id,i.synthetic,i.severity,i.source,i.payload "
                       "from aiops.runs r join aiops.incidents i on i.incident_id=r.incident_id "
                       "where r.run_id=any(%s) and r.mode='DEMO' and r.scenario_id='CI-INGEST' "
                       "and i.synthetic=true and i.source='v3-synthetic-ingestion' order by r.run_id for update of r",
                       (sorted([original,comparison]),)).fetchall()
        runs={r[0]:r[1:] for r in rows}
        require(set(runs)=={original,comparison} and runs[original][2]!=runs[comparison][2])
        old=snapshot(c,original,runs[original],verify_gate)
        new=snapshot(c,comparison,runs[comparison],verify_gate)
        envelope=read_worker(original)
        action=envelope["action_receipt"]
        binding=action["binding"]
        lab=binding["lab_action"]
        receipt_id=action["receipt_id"]
        sha=digest(action)
        require(envelope.get("classification")=="V3_E17_WORKER_RECEIPT_READBACK"
                and envelope.get("run_id")==original and envelope.get("action_receipt_sha256")==sha
                and envelope.get("production_authorized") is False
                and envelope.get("core_business_stages_qualified") is False
                and envelope.get("operational_decision")=="DENY"
                and type(envelope.get("activities_completed")) is int and envelope["activities_completed"]==1
                and type(envelope.get("history_events")) is int and 5<=envelope["history_events"]<=64
                and action.get("classification")=="SYNTHETIC_LAB_ACTION_RECEIPT"
                and re.fullmatch(r"ACT-[a-f0-9]{32}",receipt_id)
                and action.get("status")=="SIMULATED" and action.get("executed_on_host") is False
                and action.get("production_authorized") is False and action.get("operational_decision")=="DENY"
                and binding.get("run_id")==binding.get("workflow_id")==original
                and binding.get("incident_id")==runs[original][2]
                and binding.get("context_sha256")==digest([runs[original][2],original,old["refs"]])
                and re.fullmatch(r"HITL-[a-f0-9]{32}",binding.get("receipt_id",""))
                and re.fullmatch(HEX,binding.get("receipt_sha256",""))
                and lab.get("action")=="RESET_LAB_HTTP_DELAY" and lab.get("resource")==SCOPE[0]
                and re.fullmatch(r"[a-f0-9]{32}",lab.get("target_id","")))
        require(set(old["phases"])=={"baseline","incident"} and set(new["phases"])=={"baseline","incident","recovery"}
                and not ({r["evidence_id"] for r in old["refs"]}&{r["evidence_id"] for r in new["refs"]})
                and all(new["signals"].get(k)==v for k,v in old["signals"].items()))
        added=[v for k,v in new["signals"].items() if k not in old["signals"]]
        events=[v for v in added if "observation" not in v]
        require(len(added)==2 and len(events)==1)
        event=events[0]
        b,i,r=[new["phases"][p] for p in ("baseline","incident","recovery")]
        completed=timestamp(action["completed_at"])
        require(event["source"].startswith("event:")
                and event["enterprise"]["message"]=="Temporal lab action receipt "+sha+"; original run "+original
                and b[5]<i[5]<completed<=timestamp(event["enterprise"]["occurred_at"])<r[5]
                and any(v.get("observation",{}).get("phase")=="recovery" for v in added))
        recovered=i[3]>=2*b[3] and 2*r[3]<=3*b[3] and r[3]<i[3]
        require(read_worker(original)==envelope)
        payload={"classification":"V3_CORE_VERIFIED_SYNTHETIC_CHANGE","original_run_id":original,
                 "comparison_run_id":comparison,"original_incident_id":runs[original][2],
                 "comparison_incident_id":runs[comparison][2],"worker":envelope,
                 "original_evidence":old["refs"],"comparison_evidence":new["refs"],
                 "measurements":{"baseline_ms":str(b[3]),"incident_ms":str(i[3]),"recovery_ms":str(r[3]),
                                 "status":"RECOVERED" if recovered else "NOT_RECOVERED"},
                 "state_semantics":"SIMULATED_ACTION_COMPLETED_NOT_BUSINESS_RECOVERY",
                 "production_authorized":False,"executed_on_host":False,"causality_established":False,
                 "operational_decision":"DENY"}
        payload["record_sha256"]=digest(payload)
        cid="CHG-"+hashlib.sha256(("V3-E17:"+receipt_id).encode()).hexdigest()[:32]
        row=(cid,receipt_id,"Synthetic E17 lab delay reset","COMPLETED",None,completed,
             "internal-e17-simulation",[SCOPE[0]],True,payload)
        sql=("select change_id,external_id,title,state,started_at,completed_at,actor,affected_nodes,synthetic,payload "
             "from aiops.changes where change_id=%s or external_id=%s limit 2")
        existing=c.execute(sql,row[:2]).fetchall()
        if not existing:
            c.execute("insert into aiops.changes(change_id,external_id,title,state,started_at,completed_at,actor,affected_nodes,synthetic,payload) "
                      "values(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",(*row[:7],canonical(row[7]),row[8],canonical(payload)))
            existing=c.execute(sql,row[:2]).fetchall()
        require(len(existing)==1 and tuple(existing[0][:9])==row[:9] and canonical(existing[0][9])==canonical(payload))
        return {"change_id":cid,**payload}
