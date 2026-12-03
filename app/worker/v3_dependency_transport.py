"""E32 Worker transport contract, separate from capacity and E17.

The deployment supplies a fixed, authenticated transport and canonical Core
reader. One mutation only; an ambiguous failure is terminal. Receipt validation
does not establish Temporal history, physical recovery or Learn eligibility.
"""
from copy import deepcopy
from worker.v3_autonomous_contract import FIELDS,match,require,validate_dependency_result

def validate_dependency_args(args):
    require(type(args) is dict and set(args)==FIELDS
            and match(args["admission_id"],r"LAB-[a-f0-9]{32}")
            and match(args["review_id"],r"PAI-[a-f0-9]{32}")
            and all(match(args[k],r"[a-f0-9]{64}") for k in ("admission_sha256","plan_sha256")))

def execute_dependency_transport(rid,args,read_core,transport):
    args=deepcopy(args)
    validate_dependency_args(args)
    require(match(rid,r"RUN-[A-F0-9]{16}") and callable(read_core) and callable(transport))
    run=deepcopy(read_core(rid))
    require(run.get("run_id")==rid and run.get("mode")=="DEMO"
            and run.get("scenario_id")=="CI-INGEST" and run.get("status")=="CREATED"
            and match(run.get("incident_id"),r"INC-CI-INGEST-[a-f0-9]{32}"))
    aid=args["admission_id"]
    plan=transport("GET","/internal/dependency/plan/"+aid,None)
    require(type(plan) is dict and set(plan)=={"prepared","incident_type","admission_sha256"}
            and plan["admission_sha256"]==args["admission_sha256"])
    from worker.v3_autonomous_contract import DEPENDENCY_SCOPES
    import hashlib,json
    prepared=plan["prepared"]
    require(type(prepared) is dict and prepared.get("run_id")==rid
            and prepared.get("incident_id")==run["incident_id"]
            and prepared.get("review_id")==args["review_id"]
            and prepared.get("production_authorized") is False
            and prepared.get("action_authorized") is False
            and plan["incident_type"] in DEPENDENCY_SCOPES
            and hashlib.sha256(json.dumps(prepared,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()==args["plan_sha256"])
    require(read_core(rid)==run)
    # No retry, even after a timeout or partial response.
    receipt=transport("POST","/internal/dependency/restore",{"workflow_id":rid,**args})
    consumed=transport("GET","/internal/dependency/consumed/"+aid,None)
    stored=transport("GET","/internal/dependency/receipt/"+aid,None)
    validate_dependency_result(stored,run,args,consumed,prepared,plan["incident_type"])
    require(stored==receipt and read_core(rid)==run)
    return stored
