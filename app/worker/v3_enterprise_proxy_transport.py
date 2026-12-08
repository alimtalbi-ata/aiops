"""Private fixed enterprise proxy transport. At most one mutation request.
Owner enforces local deadline; Worker never interprets remote monotonic clocks.
"""
from copy import deepcopy
from datetime import datetime,timezone
import hashlib,json
from worker.v3_autonomous_contract import (FIELDS,match,require,
    validate_enterprise_proxy_consumption,ENTERPRISE_PROXY_SCOPES)

def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()

def validate_enterprise_proxy_args(args):
    require(type(args) is dict and set(args)==FIELDS
            and match(args["admission_id"],r"LAB-[a-f0-9]{32}")
            and match(args["review_id"],r"EPAI-[a-f0-9]{32}")
            and all(match(args[k],r"[a-f0-9]{64}") for k in ("admission_sha256","plan_sha256")))

def execute_enterprise_proxy_transport(rid,args,read_core,transport):
    args=deepcopy(args)
    validate_enterprise_proxy_args(args)
    require(match(rid,r"RUN-[A-F0-9]{16}") and callable(read_core) and callable(transport))
    run=deepcopy(read_core(rid))
    require(run.get("run_id")==rid and run.get("mode")=="DEMO" and run.get("scenario_id")=="CI-INGEST"
            and run.get("status")=="CREATED" and match(run.get("incident_id"),r"INC-CI-INGEST-[a-f0-9]{32}"))
    aid=args["admission_id"]
    prefix="/internal/enterprise-proxy/"
    plan=deepcopy(transport("GET",prefix+"plan/"+aid,None))
    require(type(plan) is dict and set(plan)=={"prepared","incident_type","admission_sha256"}
            and plan["admission_sha256"]==args["admission_sha256"])
    p=plan["prepared"]
    require(type(p) is dict and p.get("incident_type")==plan["incident_type"]
            and plan["incident_type"] in ENTERPRISE_PROXY_SCOPES and digest(p)==args["plan_sha256"])
    # Construct only a validation projection from the verified plan, not a
    # consumption or grant. Actual consumption is independently read below.
    binding={"review_id":args["review_id"],"run_id":rid,"incident_id":run["incident_id"],
        "workflow_id":rid,"plan_sha256":args["plan_sha256"],"context_sha256":p["binding_sha256"],
        "review_receipt_sha256":p["receipt_sha256"],"observation_sha256":p["observation_sha256"],
        "owner_id":p["owner_id"],"deadline_monotonic_ns":p["deadline_monotonic_ns"],
        "lab_action":p["lab_action"],"rule":p["profile"],"profile":p["profile"],
        "incident_type":p["incident_type"],"max_attempts":1}
    projection={"classification":"LAB_POLICY_ADMISSION_CONSUMED","admission_id":aid,
        "admission_sha256":args["admission_sha256"],"binding":binding,"consumed_at":datetime.now(timezone.utc).isoformat(),
        "execution_status":"NOT_EXECUTED","production_authorized":False,"operational_decision":"DENY","executed_on_host":False}
    validate_enterprise_proxy_consumption(run,args,projection,p)
    require(read_core(rid)==run)
    receipt=deepcopy(transport("POST",prefix+"restore",{"workflow_id":rid,**args}))
    consumed=deepcopy(transport("GET",prefix+"consumed/"+aid,None))
    stored=deepcopy(transport("GET",prefix+"receipt/"+aid,None))
    validate_enterprise_proxy_consumption(run,args,consumed,p)
    require(type(stored) is dict and set(stored)==FIELDS|{
        "classification","status","binding","policy_readback_sha256","consumed_at","completed_at",
        "worker_action_verified","learn_eligible","production_authorized","executed_on_host","operational_decision"}
        and all(stored[k]==args[k] for k in FIELDS)
        and stored["classification"]=="SYNTHETIC_ENTERPRISE_PROXY_LOCAL_ACTION"
        and stored["status"]=="FIXTURE_ACTION_COMPLETED"
        and stored["binding"]==consumed["binding"] and stored["consumed_at"]==consumed["consumed_at"]
        and stored["policy_readback_sha256"]==digest(consumed)
        and all(stored[k] is False for k in ("worker_action_verified","learn_eligible","production_authorized","executed_on_host"))
        and stored["operational_decision"]=="DENY")
    used,done=(datetime.fromisoformat(stored[k]) for k in ("consumed_at","completed_at"))
    require(used.utcoffset()==done.utcoffset()==timezone.utc.utcoffset(None)
            and 0<=(done-used).total_seconds()<=60 and stored==receipt and read_core(rid)==run)
    return stored
