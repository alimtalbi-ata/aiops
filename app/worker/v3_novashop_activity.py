"""Opt-in product Worker activity; fixed owner transport only."""
import asyncio
import os
from temporalio import activity
from worker.v3_e17_activity import read_json
from worker.v3_autonomous_contract import require,match
from worker.v3_novashop_transport import PROFILE,WORKFLOW,ACTIVITY,validate_args,validate_run,execute_transport

def configured_oci_pin():
    pin=os.environ.get("V3_NOVASHOP_OCI_S3_IMAGE")
    bom=os.environ.get("V3_NOVASHOP_OCI_BOM_SHA256")
    if pin is None and bom is None:return None
    require(match(pin,r"127\.0\.0\.1:15080/aiops-v3/nova-s3@sha256:[a-f0-9]{64}")
            and match(bom,r"sha256:[a-f0-9]{64}"))
    return pin

def novashop_enabled():
    try:configured_oci_pin()
    except ValueError:return False
    action=os.environ.get("V3_NOVASHOP_ACTIVITY_TOKEN")
    reader=os.environ.get("V3_NOVASHOP_READBACK_TOKEN")
    internal=os.environ.get("AIOPS_INTERNAL_TOKEN")
    return (os.environ.get("AIOPS_LAB_AUTONOMY_PROFILE")==PROFILE
            and os.environ.get("AIOPS_V3_BOUNDARY")=="1"
            and os.environ.get("CORE_URL")=="http://core:810"
            and os.environ.get("TEMPORAL_ADDRESS")=="temporal:7233"
            and os.environ.get("AIOPS_V3_NOVASHOP_TARGET")=="http://novashop-target:18190"
            and match(action,r"[a-f0-9]{64}") and match(reader,r"[a-f0-9]{64}")
            and isinstance(internal,str) and 32<=len(internal)<=256
            and all(33<=ord(c)<=126 for c in internal)
            and len({action,reader,internal})==3)

def novashop_run(rid):
    require(novashop_enabled() and match(rid,r"RUN-[A-F0-9]{16}"))
    data=read_json("core",810,"GET","/api/noc/runs/"+rid+"?include_ingestion_scenario=true",
                   os.environ["AIOPS_INTERNAL_TOKEN"],timeout=3)
    require(data["data_classification"]=="SYNTHETIC_CANONICAL_RUN"
            and data["live_remediation_authorized"] is False and data["runtime_authenticated"] is False
            and data["tenant_acl_qualified"] is False)
    run=data["run"];validate_run(run,rid)
    return run

def request(method,path,body):
    require(novashop_enabled())
    post=method=="POST" and path=="/internal/novashop-s3/restore" and type(body) is dict
    get=method=="GET" and body is None and match(path,r"/internal/novashop-s3/(plan|consumed|receipt)/LAB-[a-f0-9]{32}")
    require(post or get)
    token=os.environ["V3_NOVASHOP_ACTIVITY_TOKEN" if post else "V3_NOVASHOP_READBACK_TOKEN"]
    return read_json("novashop-target",18190,method,path,token,body,timeout=12 if post else 3)

@activity.defn(name=ACTIVITY)
async def novashop_restore(args:dict)->dict:
    info=activity.info()
    require(novashop_enabled() and info.attempt==1 and info.workflow_type==WORKFLOW
            and info.task_queue=="aiops-v3-boundary")
    validate_args(args)
    return await asyncio.to_thread(execute_transport,info.workflow_id,args,novashop_run,request,expected_oci_image=configured_oci_pin())
