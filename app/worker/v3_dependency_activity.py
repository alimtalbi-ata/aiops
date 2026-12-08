"""Opt-in E32 product Worker activity. Fixed private destination, no retries.

The owner deployment is not installed by this module. Until it is provisioned,
the standard product profiles stay unchanged and E32 remains disabled.
"""
import asyncio
import os
from temporalio import activity
from worker.v3_e17_activity import read_json
from worker.v3_autonomous_contract import DEPENDENCY_PROFILE,require,match
from worker.v3_dependency_transport import execute_dependency_transport,validate_dependency_args
from worker.v3_e32_policy_transport import execute_e32_policy_transport,OWNER_PREFIX,TEMPORAL_RUN_ID

WORKFLOW="DependencyAutonomousRecoveryWorkflow"
ACTIVITY="v3_dependency_autonomous_restore"

def dependency_enabled():
    action=os.environ.get("V3_DEPENDENCY_ACTIVITY_TOKEN")
    reader=os.environ.get("V3_DEPENDENCY_READBACK_TOKEN")
    internal=os.environ.get("AIOPS_INTERNAL_TOKEN")
    return (os.environ.get("AIOPS_LAB_AUTONOMY_PROFILE")==DEPENDENCY_PROFILE
            and os.environ.get("AIOPS_V3_BOUNDARY")=="1"
            and os.environ.get("CORE_URL")=="http://core:810"
            and os.environ.get("TEMPORAL_ADDRESS")=="temporal:7233"
            and os.environ.get("AIOPS_V3_DEPENDENCY_TARGET")=="http://dependency-target:818"
            and match(action,r"[a-f0-9]{64}") and match(reader,r"[a-f0-9]{64}")
            and isinstance(internal,str) and 32<=len(internal)<=256
            and all(33<=ord(c)<=126 for c in internal)
            and len({action,reader,internal})==3)

def dependency_run(rid):
    require(dependency_enabled() and match(rid,r"RUN-[A-F0-9]{16}"))
    data=read_json("core",810,"GET","/api/noc/runs/"+rid+"?include_ingestion_scenario=true",
                   os.environ["AIOPS_INTERNAL_TOKEN"],timeout=3)
    run=data["run"]
    require(data["data_classification"]=="SYNTHETIC_CANONICAL_RUN"
            and data["live_remediation_authorized"] is False
            and data["runtime_authenticated"] is False and data["tenant_acl_qualified"] is False
            and run["run_id"]==rid and run["mode"]=="DEMO" and run["scenario_id"]=="CI-INGEST"
            and run["status"]=="CREATED" and match(run["incident_id"],r"INC-CI-INGEST-[a-f0-9]{32}"))
    return run

def dependency_request(method,path,body):
    require(dependency_enabled())
    post=method=="POST" and path=="/internal/dependency/restore" and type(body) is dict
    get=method=="GET" and body is None and match(path,r"/internal/dependency/(plan|consumed|receipt)/LAB-[a-f0-9]{32}")
    require(post or get)
    token=os.environ["V3_DEPENDENCY_ACTIVITY_TOKEN" if post else "V3_DEPENDENCY_READBACK_TOKEN"]
    return read_json("dependency-target",818,method,path,token,body,timeout=20 if post else 3)

def e32_policy_worker_enabled():
    token=os.environ.get("V3_E32_CACHE_CONSUMER_TOKEN")
    return (dependency_enabled()
            and os.environ.get("AIOPS_V3_E32_CACHE_POLICY_WORKER")=="1"
            and os.environ.get("AIOPS_V3_E32_CACHE_POLICY_URL")=="http://policy:813"
            and match(token,r"[a-f0-9]{64}") and token not in {
                os.environ.get(k) for k in ("V3_DEPENDENCY_ACTIVITY_TOKEN",
                    "V3_DEPENDENCY_READBACK_TOKEN","V3_DEPENDENCY_POLICY_READBACK_TOKEN",
                    "V3_E32_CACHE_ISSUER_TOKEN","AIOPS_INTERNAL_TOKEN")})


def e32_policy_consume(body):
    require(e32_policy_worker_enabled())
    return read_json("policy",813,"POST",OWNER_PREFIX+"consume",
                     os.environ["V3_E32_CACHE_CONSUMER_TOKEN"],body,timeout=12)


def e32_cache_owner_request(method,path,body):
    require(e32_policy_worker_enabled())
    post=method=="POST" and path==OWNER_PREFIX+"restore" and type(body) is dict
    get=method=="GET" and body is None and match(path,r"/internal/e32-cache/(plan|receipt)/LAB-[a-f0-9]{32}")
    require(post or get)
    token=os.environ["V3_DEPENDENCY_ACTIVITY_TOKEN" if post else "V3_DEPENDENCY_READBACK_TOKEN"]
    return read_json("dependency-target",818,method,path,token,body,timeout=20 if post else 3)


@activity.defn(name=ACTIVITY)
async def dependency_restore(args:dict)->dict:
    info=activity.info()
    require(dependency_enabled() and info.attempt==1 and info.workflow_type==WORKFLOW
            and info.task_queue=="aiops-v3-boundary")
    validate_dependency_args(args)
    if os.environ.get("AIOPS_V3_E32_CACHE_POLICY_WORKER")=="1":
        require(e32_policy_worker_enabled() and match(info.workflow_run_id, TEMPORAL_RUN_ID))
        return await asyncio.to_thread(execute_e32_policy_transport,info.workflow_id,args,
                                       dependency_run,e32_cache_owner_request,e32_policy_consume,
                                       temporal_run_id=info.workflow_run_id)
    return await asyncio.to_thread(execute_dependency_transport,info.workflow_id,args,dependency_run,dependency_request)
