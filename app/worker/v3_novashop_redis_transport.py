"""NovaShop native Worker private transport; no Docker socket or arbitrary command.
The Policy and owner endpoints must be provisioned independently before enabling.
"""
import hashlib
import json
import re
import time
from datetime import datetime, timezone

PROFILE="NOVASHOP_REDIS_SWARM_LAB_V1"
ACTION="RESTORE_NOVASHOP_REDIS_ONE_REPLICA"
RESOURCE="novashop-redis"
PREFIX="/internal/novashop-redis/"

def match(value,pattern):
    return isinstance(value,str) and re.fullmatch(pattern,value) is not None

def require(ok):
    if not ok: raise ValueError("unverified NovaShop Worker boundary")

def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()

def validate_args(args):
    require(type(args) is dict and set(args)=={"admission_id","admission_sha256"}
        and match(args["admission_id"],r"LAB-[a-f0-9]{32}") and match(args["admission_sha256"],r"[a-f0-9]{64}"))

def validate_policy(saved,args,run,*,clock=time.time):
    require(type(saved) is dict and set(saved)=={"record","admission_sha256","consumed_at"})
    r=saved["record"]; b=r["binding"]
    require(saved["admission_sha256"]==args["admission_sha256"]==digest(r)
        and r["admission_id"]==args["admission_id"] and r["classification"]=="LAB_POLICY_ADMISSION"
        and r["production_authorized"] is False and r["executed_on_host"] is False
        and r["operational_decision"]=="DENY" and r["ttl_seconds"]==60
        and b["profile"]==b["rule"]==PROFILE and b["incident_type"]=="NOVASHOP_REDIS_DOWN"
        and b["run_id"]==b["workflow_id"]==run["run_id"] and b["incident_id"]==run["incident_id"]
        and match(b["review_id"],r"NRI-[a-f0-9]{32}") and b["max_attempts"]==1
        and all(match(b[k],r"[a-f0-9]{64}") for k in ("plan_sha256","context_sha256","review_receipt_sha256","renewal_sha256"))
        and type(b["lab_action"]) is dict and set(b["lab_action"])=={"action","resource","target_id"}
        and b["lab_action"]["action"]==ACTION and b["lab_action"]["resource"]==RESOURCE
        and match(b["lab_action"]["target_id"],r"[a-f0-9]{32}"))
    issued=datetime.fromisoformat(r["issued_at"])
    now=clock()
    require(issued.utcoffset()==timezone.utc.utcoffset(None)
        and 0<=now-issued.timestamp()<60 and 0<b["observations_expire_at_unix"]-now<=20)
    return b

def execute_transport(rid,args,temporal_run_id,read_core,policy_request,owner_request):
    validate_args(args)
    require(match(rid,r"RUN-[A-F0-9]{16}") and match(temporal_run_id,r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}"))
    run=read_core(rid)
    require(run["run_id"]==rid and run["mode"]=="DEMO" and run["scenario_id"]=="CI-INGEST"
        and run["status"]=="CREATED" and match(run["incident_id"],r"INC-CI-INGEST-[a-f0-9]{32}"))
    aid=args["admission_id"]
    saved=policy_request("GET",PREFIX+"admission/"+aid,None)
    binding=validate_policy(saved,args,run)
    require(saved["consumed_at"] is None and read_core(rid)==run)
    consumed=policy_request("POST",PREFIX+"consume",{"workflow_id":rid,**args})
    require(consumed["classification"]=="LAB_POLICY_ADMISSION_CONSUMED"
        and consumed["admission_id"]==aid and consumed["admission_sha256"]==args["admission_sha256"]
        and consumed["binding"]==binding and consumed["execution_status"]=="NOT_EXECUTED"
        and consumed["production_authorized"] is False and consumed["executed_on_host"] is False
        and consumed["operational_decision"]=="DENY")
    used=policy_request("GET",PREFIX+"admission/"+aid,None)
    require(validate_policy(used,args,run)==binding and used["record"]==saved["record"]
        and used["consumed_at"]==consumed["consumed_at"] and used["consumed_at"] is not None
        and read_core(rid)==run)
    # The owner must use its own Policy reader and version-fenced effect.
    # No caller-supplied receipt or Docker specification is sent.
    result=owner_request("POST",PREFIX+"restore",{"workflow_id":rid,"temporal_run_id":temporal_run_id,**args})
    stored=owner_request("GET",PREFIX+"receipt/"+aid,None)
    require(result==stored and type(stored) is dict and set(stored)=={"record","effect_sha256"})
    r=stored["record"]
    require(digest(r)==stored["effect_sha256"] and r["classification"]=="NOVASHOP_NATIVE_OWNER_EFFECT"
        and r["admission_id"]==aid and r["admission_sha256"]==args["admission_sha256"]
        and r["run_id"]==rid and r["temporal_run_id"]==temporal_run_id
        and r["target_id"]==binding["lab_action"]["target_id"] and r["renewal_sha256"]==binding["renewal_sha256"]
        and match(r["service_id"],r"[a-z0-9]{25}") and type(r["version_before"]) is int and r["version_before"]>0
        and type(r["version_after"]) is int and r["version_after"]>r["version_before"]
        and digest([r["service_id"],r["version_before"]])[:32]==r["target_id"]
        and r["replicas_before"]==0 and r["replicas_after"]==1 and r["attempts"]==1
        and r["execution_status"]=="SWARM_UPDATE_READ_BACK" and r["production_authorized"] is False
        and r["operational_decision"]=="DENY" and r["aiops_verify_attested"] is False
        and read_core(rid)==run)
    return stored
