"""Read-only native E17 terminal evidence, while the verified LAB is still alive.

Reuses the existing installed harness's pinned Docker/Compose and SQL adapters.
No additional action, grant, workflow, or runtime service. The archived native
event projection excludes raw inputs, credentials and identity claims.
"""
import hashlib
import json
from pathlib import Path
import re

HERE=Path(__file__).resolve().parent


def require(ok,reason):
    if not ok:
        raise ValueError(reason)


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":"),
                                     allow_nan=False).encode()).hexdigest()


def pins(episode, report):
    projection=report["verification"]
    verified=projection["verification"]
    worker=projection["worker"]
    action=worker["action_receipt"]
    binding=action["binding"]
    rid=episode["run_id"]
    other=verified["comparison_run_id"]
    require(all(type(v) is str and re.fullmatch(r"RUN-[A-F0-9]{16}",v) for v in (rid,other))
            and rid!=other and rid==report["run_id"]==worker["run_id"]==verified["original_run_id"]
            ==binding["run_id"]==binding["workflow_id"]
            and re.fullmatch(r"INC-CI-INGEST-[a-f0-9]{32}",episode["incident_id"])
            and episode["incident_id"]==binding["incident_id"]
            and episode["context_sha256"]==binding["context_sha256"]
            and episode["lab_action"]==binding["lab_action"]
            and worker["action_receipt_sha256"]==verified["action_receipt_sha256"]==digest(action)
            and worker["activities_completed"]==1 and worker["history_events"]==report["history_events"]
            and 5<=report["history_events"]<=64 and verified["status"]=="RECOVERED"
            and all(x.get("production_authorized") is False for x in
                    (episode,report,projection,worker,verified,action)),
            "unverified terminal pins")
    refs={}
    for run,key in ((rid,"original_evidence"),(other,"comparison_evidence")):
        rows=verified[key]
        require(type(rows) is list and 1<=len(rows)<=20 and
                all(type(x) is dict and set(x)=={"evidence_id","payload_hash"}
                    and re.fullmatch(r"EVD-[A-F0-9]{16}",x["evidence_id"])
                    and re.fullmatch(r"[a-f0-9]{64}",x["payload_hash"]) for x in rows)
                and len({x["evidence_id"] for x in rows})==len(rows),"invalid Evidence pins")
        refs[run]=sorted(rows,key=lambda x:x["evidence_id"])
    require(not {x["evidence_id"] for x in refs[rid]} & {x["evidence_id"] for x in refs[other]},
            "shared Evidence identities")
    return {"run_id":rid,"comparison_run_id":other,"incident_id":episode["incident_id"],
            "tenant":episode["tenant_id"],"action_receipt":action,
            "action_receipt_sha256":digest(action),"history_events":report["history_events"],"refs":refs}


def sql_query(p):
    rid,other=p["run_id"],p["comparison_run_id"]
    require(all(re.fullmatch(r"RUN-[A-F0-9]{16}",v) for v in (rid,other)),"invalid SQL pins")
    return f"""BEGIN TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY;
SELECT json_build_object(
 'runs',(SELECT json_agg(row_to_json(q) ORDER BY q.run_id) FROM (
   SELECT r.run_id,r.incident_id,r.mode,r.scenario_id,r.status,r.version,o.tenant_id,o.batch_sha256,
          i.synthetic,i.source
   FROM aiops.runs r JOIN aiops.e17_lab_ownership o ON o.run_id=r.run_id AND o.incident_id=r.incident_id
   JOIN aiops.incidents i ON i.incident_id=r.incident_id
   WHERE r.run_id IN ('{rid}','{other}')) q),
 'evidence',(SELECT json_agg(row_to_json(q) ORDER BY q.run_id,q.evidence_id) FROM (
   SELECT provenance->>'run_id' AS run_id,evidence_id,payload_hash
   FROM aiops.evidence WHERE provenance->>'run_id' IN ('{rid}','{other}')) q),
 'policy',(SELECT json_agg(row_to_json(q) ORDER BY q.run_id) FROM (
   SELECT run_id,state,decision FROM aiops.gates WHERE stage='POLICY' AND run_id IN ('{rid}','{other}')) q),
 'grants',(SELECT json_agg(row_to_json(q) ORDER BY q.run_id) FROM (
   SELECT run_id,incident_id,tenant_id,resource,target_id,action,context_sha256,permission,revoked
   FROM aiops.e17_lab_decision_grants WHERE run_id IN ('{rid}','{other}')) q)
);
COMMIT;"""


def validate_sql(data,p):
    require(type(data) is dict and set(data)=={"runs","evidence","policy","grants"},"foreign SQL projection")
    rid,other=p["run_id"],p["comparison_run_id"]
    runs=data["runs"]
    require(type(runs) is list and len(runs)==2 and {r["run_id"] for r in runs}=={rid,other},"wrong owned runs")
    for row in runs:
        require(row["tenant_id"]==p["tenant"] and row["mode"]=="DEMO" and row["scenario_id"]=="CI-INGEST"
                and row["synthetic"] is True and row["source"]=="v3-synthetic-ingestion"
                and re.fullmatch(r"[a-f0-9]{64}",row["batch_sha256"])
                and row["incident_id"]=="INC-CI-INGEST-"+row["batch_sha256"][:32]
                and (row["run_id"]!=rid or row["incident_id"]==p["incident_id"]),
                "SQL ownership mismatch")
    expected=[{"run_id":run,**row} for run,rows in p["refs"].items() for row in rows]
    require(sorted(data["evidence"],key=lambda x:(x["run_id"],x["evidence_id"]))==
            sorted(expected,key=lambda x:(x["run_id"],x["evidence_id"])),"native Evidence mismatch")
    require(sorted(data["policy"],key=lambda x:x["run_id"])==
            sorted([{"run_id":run,"state":"PASS","decision":"SIMULATE"} for run in (rid,other)],
                   key=lambda x:x["run_id"]),"native Policy mismatch")
    b=p["action_receipt"]["binding"]
    require(data["grants"]==[{"run_id":rid,"incident_id":p["incident_id"],"tenant_id":p["tenant"],
            **b["lab_action"],"context_sha256":b["context_sha256"],"permission":"e17:decide","revoked":False}],
            "native grant mismatch")
    return data


def collect(run,sql,emit,episode,report,source_sha):
    p=pins(episode,report)
    native=validate_sql(json.loads(sql(sql_query(p))),p)
    emit("named-postgres-native.json",{"classification":"V3_E17_POSTGRES_NATIVE_READBACK",
         "source_sha":source_sha,"run_id":p["run_id"],"comparison_run_id":p["comparison_run_id"],
         "snapshot":native,"snapshot_sha256":digest(native),"production_authorized":False})
    binding=p["action_receipt"]["binding"]
    result=json.loads(run("exec","-T","worker","python","-",
        p["run_id"],binding["receipt_id"],binding["receipt_sha256"],
        p["action_receipt_sha256"],str(p["history_events"]),
        data=(HERE/"e17_native_temporal_probe.py").read_bytes(),timeout=30))
    require(result["workflow_id"]==p["run_id"] and result["action_receipt_sha256"]==p["action_receipt_sha256"]
            and result["history_events"]==p["history_events"] and result["activity_attempt"]==1
            and result["event_projection_sha256"]==digest(result["events"])
            and result["production_authorized"] is False,"native Temporal mismatch")
    emit("named-temporal-native.json",{"source_sha":source_sha,**result})
    return native,result


def verify_reconciliation(sql,emit,receipt,episode,report,source_sha,native,temporal):
    p=pins(episode,report)
    rid,other=p["run_id"],p["comparison_run_id"]
    require(receipt["classification"]=="V3_E17_CORE_RECONCILIATION_RECORDED"
            and receipt["run_id"]==rid and receipt["incident_id"]==episode["incident_id"]
            and receipt["comparison_run_id"]==other and receipt["tenant"]==episode["tenant_id"]
            and receipt["status"]=="RESOLVED" and receipt["component_verdict"]=="RECOVERED"
            and receipt["expected_version"]==1 and receipt["final_version"]==4
            and receipt["temporal_run_id"]==temporal["temporal_run_id"]
            and receipt["temporal_history_sha256"]==temporal["event_projection_sha256"]
            and receipt["action_receipt_sha256"]==p["action_receipt_sha256"]
            and receipt["hitl_receipt_sha256"]==p["action_receipt"]["binding"]["receipt_sha256"]
            and receipt["verify_sha256"]==digest(report["verification"]["verification"])
            and receipt["evidence"]==p["refs"] and receipt["idempotent"] is False
            and receipt["production_authorized"] is False and receipt["learn_eligible"] is False
            and receipt["action_authorized"] is False and receipt["causality_established"] is False,
            "foreign Core reconciliation receipt")
    require({row["run_id"]:(row["status"],row["version"]) for row in native["runs"]}
            =={rid:("RESOLVED",4),other:("CREATED",1)},"native terminal states differ")
    snapshot=reconciliation_snapshot(sql,rid)
    require(snapshot=={"events":[{k:v for k,v in receipt.items() if k!="idempotent"}],
                       "stage":"PASS","learn":"PENDING","commands":2},"native reconciliation event differs")
    readback={"classification":"V3_E17_CORE_NATIVE_RECONCILIATION_READBACK",
         "source_sha":source_sha,"run_id":rid,"receipt":receipt,"native":snapshot,
         "native_sha256":digest(snapshot),"production_authorized":False}
    emit("named-core-reconciliation.json",readback)
    return readback


def reconciliation_snapshot(sql,rid):
    require(re.fullmatch(r"RUN-[A-F0-9]{16}",rid),"invalid reconciliation run")
    return json.loads(sql(f"""BEGIN TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY;
SELECT json_build_object(
 'events',(SELECT json_agg(payload) FROM aiops.run_events WHERE run_id='{rid}' AND event_type='E17_OUTCOME_RECONCILED'),
 'stage',(SELECT state FROM aiops.run_stage_state WHERE run_id='{rid}' AND stage='RECONCILE'),
 'learn',(SELECT state FROM aiops.run_stage_state WHERE run_id='{rid}' AND stage='LEARN'),
 'commands',(SELECT count(*) FROM aiops.command_receipts WHERE run_id='{rid}' AND command IN ('START','RESOLVE')));
COMMIT;"""))
