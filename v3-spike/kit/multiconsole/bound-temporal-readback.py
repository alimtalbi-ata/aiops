"""Native Temporal audit workflow for one bound ingestion Run, isolated CI only.

This does not register with the product execution queue and never advances
a business stage, writes Core, runs a command, or authorizes remediation.
"""
import asyncio
import hashlib
import json
import os
import re
from datetime import timedelta
import requests
from temporalio import activity, workflow
from temporalio.client import Client
from temporalio.common import RetryPolicy, WorkflowIDReusePolicy
from temporalio.api.enums.v1 import EventType
from temporalio.worker import Worker

QUEUE="aiops-v3-bound-readback-ci"

def require(ok,msg):
    if not ok:
        raise ValueError(msg)

def checked_refs(items):
    require(type(items) is list and len(items)==2,"two references")
    refs={}
    for x in items:
        e=x["evidence_id"]; h=x["payload_hash"]
        require(re.fullmatch(r"EVD-[A-F0-9]{16}",e) and re.fullmatch(r"[a-f0-9]{64}",h) and e not in refs,"reference")
        refs[e]=h
    return refs

def validate(b):
    require(type(b) is dict and set(b)=={"classification","source_sha","run_id","incident_id","root","evidence","production_authorized"},"binding")
    require(b["classification"]=="V3_BOUND_INGESTION_DEMO" and b["source_sha"]==os.environ["V3_BOUND_SOURCE_SHA"]
            and re.fullmatch(r"[a-f0-9]{40}",b["source_sha"]) and b["production_authorized"] is False
            and re.fullmatch(r"RUN-[A-F0-9]{16}",b["run_id"]) and re.fullmatch(r"INC-CI-INGEST-[a-f0-9]{32}",b["incident_id"])
            and b["root"]=="NODE-CI-ROOT","scope")
    return checked_refs(b["evidence"])

def get(base,path):
    with requests.Session() as session:
        session.trust_env=False
        with session.get(base+path,headers={"Authorization":"Bearer "+os.environ["AIOPS_INTERNAL_TOKEN"]},
                         timeout=(3,8),allow_redirects=False,stream=True) as resp:
            require(resp.status_code==200,"readback HTTP")
            raw=bytearray()
            for chunk in resp.iter_content(8192):
                raw.extend(chunk)
                require(len(raw)<=65536,"bounded response")
            return json.loads(raw)

@activity.defn(name="v3_bound_verify_canonical_readback")
async def verify(b):
    def read():
        refs=validate(b)
        rid=b["run_id"]
        core=get("http://core:810","/api/noc/runs/"+rid+"?include_ingestion_scenario=true")
        require(core["data_classification"]=="SYNTHETIC_CANONICAL_RUN" and core["tenant_acl_qualified"] is False
                and core["live_remediation_authorized"] is False,"NOC fence")
        require(core["run"]=={"run_id":rid,"incident_id":b["incident_id"],"mode":"DEMO","status":"CREATED","scenario_id":"CI-INGEST"},"Core identity")
        rows=get("http://evidence:812","/api/evidence?run_id="+rid+"&limit=20")["items"]
        require(checked_refs(rows)==refs,"Evidence identity")
        for row in rows:
            payload=row["payload"]
            require(row["source"]=="v3-synthetic-ingestion" and row["provenance"]["synthetic"] is True
                    and row["provenance"]["run_id"]==rid and payload["run_id"]==rid
                    and payload["incident_id"]==b["incident_id"] and payload["resource"]==b["root"],"Evidence scope")
            require(hashlib.sha256(json.dumps(payload,sort_keys=True,separators=(",",":")).encode()).hexdigest()==row["payload_hash"],"Evidence digest")
        actual=get("http://core:810","/api/runs/"+rid)
        require(actual["run"]["status"]=="CREATED" and actual["run"]["incident_id"]==b["incident_id"],"Core detail")
        gates=[g for g in actual["gates"] if g["stage"]=="POLICY"]
        require(len(gates)==1 and gates[0]["state"]=="PASS" and gates[0]["decision"]=="SIMULATE"
                and set(gates[0]["evidence_ids"])==set(refs),"stored simulation gate")
        return {"classification":"V3_TEMPORAL_CANONICAL_READBACK_ONLY","run_id":rid,"incident_id":b["incident_id"],
                "source_sha":b["source_sha"],"evidence":b["evidence"],"core_status":"CREATED","policy_gate":"SIMULATE",
                "operational_decision":"DENY","execution_submitted":False,"production_authorized":False}
    return await asyncio.to_thread(read)

# Only this isolated CI audit worker uses the non-sandboxed stdin module.
# The workflow has no I/O; the activity owns all strictly bounded reads.
@workflow.defn(sandboxed=False)
class V3CanonicalReadbackWorkflow:
    @workflow.run
    async def run(self,b:dict)->dict:
        return await workflow.execute_activity("v3_bound_verify_canonical_readback",b,result_type=dict,
            start_to_close_timeout=timedelta(seconds=30),schedule_to_close_timeout=timedelta(seconds=40),
            retry_policy=RetryPolicy(maximum_attempts=1))

async def main():
    require(os.environ.get("AIOPS_V3_BOUND_READBACK_CI")=="1" and os.environ.get("AIOPS_V3_BOUNDARY")=="1"
            and os.environ["CORE_URL"]=="http://core:810" and os.environ["TEMPORAL_ADDRESS"]=="temporal:7233","explicit LAB")
    b=json.loads(os.environ["V3_BOUND_BINDING_JSON"])
    validate(b)
    c=await Client.connect("temporal:7233")
    wid="V3-READBACK-"+b["run_id"]
    async with Worker(c,task_queue=QUEUE,workflows=[V3CanonicalReadbackWorkflow],activities=[verify]):
        h=await c.start_workflow(V3CanonicalReadbackWorkflow.run,b,id=wid,task_queue=QUEUE,
            id_reuse_policy=WorkflowIDReusePolicy.REJECT_DUPLICATE,execution_timeout=timedelta(seconds=75))
        result=await asyncio.wait_for(h.result(),timeout=80)
        history=await h.fetch_history()
        types=[EventType.Name(e.event_type) for e in history.events]
        require(types.count("EVENT_TYPE_ACTIVITY_TASK_COMPLETED")==1 and types[-1]=="EVENT_TYPE_WORKFLOW_EXECUTION_COMPLETED","native history")
        require(result["run_id"]==b["run_id"] and result["incident_id"]==b["incident_id"]
                and checked_refs(result["evidence"])==checked_refs(b["evidence"]),"result identity")
        result.update(result="PASS",workflow_id=wid,temporal_run_id=h.result_run_id,history_events=len(types),
                      activity_completions=1,event_type_sha256=hashlib.sha256(json.dumps(types).encode()).hexdigest())
        print(json.dumps(result,sort_keys=True))

if __name__=="__main__":
    asyncio.run(main())
