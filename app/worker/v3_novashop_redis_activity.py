"""Explicitly opt-in NovaShop product Worker. No owner deployment is implied."""
import asyncio
import os
from temporalio import activity
from worker.v3_e17_activity import read_json
from worker.v3_novashop_redis_transport import PROFILE,PREFIX,match,require,validate_args,execute_transport

WORKFLOW="NovaShopProductRecoveryWorkflow"
ACTIVITY="v3_novashop_redis_restore"

def novashop_enabled():
    tokens=[os.environ.get(k) for k in ("V3_NOVASHOP_POLICY_TOKEN","V3_NOVASHOP_OWNER_READ_TOKEN","V3_NOVASHOP_OWNER_ACTION_TOKEN")]
    internal=os.environ.get("AIOPS_INTERNAL_TOKEN")
    return (os.environ.get("AIOPS_V3_BOUNDARY")=="1"
        and os.environ.get("AIOPS_LAB_AUTONOMY_PROFILE")==PROFILE
        and os.environ.get("CORE_URL")=="http://core:810" and os.environ.get("TEMPORAL_ADDRESS")=="temporal:7233"
        and os.environ.get("V3_NOVASHOP_POLICY_URL")=="http://policy:813"
        and os.environ.get("V3_NOVASHOP_OWNER_URL")=="http://novashop-owner:819"
        and all(match(t,r"[a-f0-9]{64}") for t in tokens)
        and isinstance(internal,str) and 32<=len(internal)<=256
        and len(set(tokens+[internal]))==4)

def novashop_run(rid):
    require(novashop_enabled() and match(rid,r"RUN-[A-F0-9]{16}"))
    data=read_json("core",810,"GET","/api/noc/runs/"+rid+"?include_ingestion_scenario=true",
                   os.environ["AIOPS_INTERNAL_TOKEN"],timeout=3)
    run=data["run"]
    require(data["data_classification"]=="SYNTHETIC_CANONICAL_RUN"
        and data["live_remediation_authorized"] is False and data["runtime_authenticated"] is False
        and data["tenant_acl_qualified"] is False and run["run_id"]==rid and run["mode"]=="DEMO"
        and run["scenario_id"]=="CI-INGEST" and run["status"]=="CREATED"
        and match(run["incident_id"],r"INC-CI-INGEST-[a-f0-9]{32}"))
    return run

def policy_request(method,path,body):
    require(novashop_enabled() and ((method=="GET" and body is None and match(path,PREFIX+r"admission/LAB-[a-f0-9]{32}"))
        or (method=="POST" and path==PREFIX+"consume" and type(body) is dict)))
    return read_json("policy",813,method,path,os.environ["V3_NOVASHOP_POLICY_TOKEN"],body,timeout=4)

def owner_request(method,path,body):
    require(novashop_enabled() and ((method=="GET" and body is None and match(path,PREFIX+r"receipt/LAB-[a-f0-9]{32}"))
        or (method=="POST" and path==PREFIX+"restore" and type(body) is dict)))
    token=os.environ["V3_NOVASHOP_OWNER_ACTION_TOKEN" if method=="POST" else "V3_NOVASHOP_OWNER_READ_TOKEN"]
    return read_json("novashop-owner",819,method,path,token,body,timeout=10 if method=="POST" else 3)

@activity.defn(name=ACTIVITY)
async def novashop_restore(args:dict)->dict:
    info=activity.info()
    require(novashop_enabled() and info.attempt==1 and info.workflow_type==WORKFLOW and info.task_queue=="aiops-v3-boundary")
    validate_args(args)
    return await asyncio.to_thread(execute_transport,info.workflow_id,args,info.workflow_run_id,novashop_run,policy_request,owner_request)
