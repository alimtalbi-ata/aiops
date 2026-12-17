"""NovaShop fixed S3 Worker contract, separate from E17, capacity and E32.
The target owner alone consumes the admission and performs the fixed effect.
No retry and no Docker socket in the product Worker.
"""
from copy import deepcopy
from datetime import datetime,timezone
import hashlib
import json
from worker.v3_autonomous_contract import FIELDS,match,require

PROFILE="NOVASHOP_S3_DISPOSABLE_LAB_V1"
WORKFLOW="NovaShopS3RecoveryWorkflow"
ACTIVITY="v3_novashop_s3_restore"
ACTION="RESTORE_LAB_S3_SINGLE_REPLICA"
RESOURCE="NODE-CI-ENT-NOVASHOP-S3"

def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()

def validate_args(args):
    require(type(args) is dict and set(args)==FIELDS
            and match(args["admission_id"],r"LAB-[a-f0-9]{32}")
            and match(args["review_id"],r"NSP-[a-f0-9]{32}")
            and all(match(args[k],r"[a-f0-9]{64}") for k in ("admission_sha256","plan_sha256")))

def validate_run(run,rid):
    require(type(run) is dict and run.get("run_id")==rid and match(rid,r"RUN-[A-F0-9]{16}")
            and run.get("mode")=="DEMO" and run.get("status")=="CREATED" and run.get("scenario_id")=="CI-INGEST"
            and match(run.get("incident_id"),r"INC-CI-INGEST-[a-f0-9]{32}"))

def validate_image(image,expected_oci_image=None):
    """Deployment-owned pin, never a request-supplied digest.
    Default source contract remains unchanged; no implicit OCI acceptance.
    """
    require(isinstance(image,str))
    if expected_oci_image is None:
        # A digest suffix must be a complete immutable SHA-256 reference.
        require(image == "chrislusf/seaweedfs:4.54" or
                match(image, r"chrislusf/seaweedfs:4\\.54@sha256:[a-f0-9]{64}"))
    else:
        require(match(expected_oci_image,r"127\.0\.0\.1:15080/aiops-v3/nova-s3@sha256:[a-f0-9]{64}")
                and image==expected_oci_image)

def validate_target(target,replicas,*,expected_oci_image=None):
    require(type(target) is dict and set(target)=={"service_id","service_version","replicas","image","volume","spec_sha256"}
            and match(target["service_id"],r"[a-z0-9]{25}") and type(target["service_version"]) is int and target["service_version"]>0
            and type(target["replicas"]) is int and target["replicas"]==replicas
            and target["volume"]=="novashop_s3data" and match(target["spec_sha256"],r"[a-f0-9]{64}"))
    validate_image(target["image"],expected_oci_image)

def validate_state(state,run,args,*,consumed,expected_oci_image=None):
    require(type(state) is dict and set(state)=={"record","admission_sha256","consumed_at"}
            and state["admission_sha256"]==args["admission_sha256"])
    record=state["record"]
    require(type(record) is dict and set(record)=={"classification","admission_id","binding","issued_at","ttl_seconds","production_authorized","operational_decision","executed_on_host"}
            and record["classification"]=="LAB_POLICY_ADMISSION" and record["admission_id"]==args["admission_id"]
            and record["production_authorized"] is False and record["executed_on_host"] is False
            and record["operational_decision"]=="DENY" and type(record["ttl_seconds"]) is int and record["ttl_seconds"]==60
            and digest(record)==state["admission_sha256"])
    b=record["binding"]
    require(type(b) is dict and set(b)=={"review_id","run_id","incident_id","workflow_id","plan_sha256","context_sha256",
            "review_receipt_sha256","observation_sha256","deadline_monotonic_ns","lab_action","target","rule","profile","max_attempts"}
            and b["review_id"]==args["review_id"] and b["plan_sha256"]==args["plan_sha256"]
            and b["run_id"]==b["workflow_id"]==run["run_id"] and b["incident_id"]==run["incident_id"]
            and b["rule"]==b["profile"]==PROFILE and type(b["max_attempts"]) is int and b["max_attempts"]==1
            and type(b["deadline_monotonic_ns"]) is int and b["deadline_monotonic_ns"]>0
            and all(match(b[k],r"[a-f0-9]{64}") for k in ("context_sha256","review_receipt_sha256","observation_sha256")))
    target=b["target"];validate_target(target,0,expected_oci_image=expected_oci_image)
    require(b["lab_action"]=={"action":ACTION,"resource":RESOURCE,"target_id":target["service_id"]}
            and b["plan_sha256"]==digest([PROFILE,ACTION,target,b["review_receipt_sha256"]]))
    issued=datetime.fromisoformat(record["issued_at"])
    require(issued.utcoffset()==timezone.utc.utcoffset(None))
    if consumed:
        used=datetime.fromisoformat(state["consumed_at"])
        require(used.utcoffset()==timezone.utc.utcoffset(None) and 0<=(used-issued).total_seconds()<=60)
    else:
        require(state["consumed_at"] is None and 0<=(datetime.now(timezone.utc)-issued).total_seconds()<=60)
    return b

def execute_transport(rid,args,read_core,transport,*,expected_oci_image=None):
    args=deepcopy(args);validate_args(args)
    run=deepcopy(read_core(rid));validate_run(run,rid)
    aid=args["admission_id"]
    plan=transport("GET","/internal/novashop-s3/plan/"+aid,None)
    binding=validate_state(plan,run,args,consumed=False,expected_oci_image=expected_oci_image)
    require(read_core(rid)==run)
    # Exactly one POST. If any subsequent read fails, never retry the effect.
    receipt=transport("POST","/internal/novashop-s3/restore",{"workflow_id":rid,**args})
    used=transport("GET","/internal/novashop-s3/consumed/"+aid,None)
    require(validate_state(used,run,args,consumed=True,expected_oci_image=expected_oci_image)==binding and used["record"]==plan["record"])
    stored=transport("GET","/internal/novashop-s3/receipt/"+aid,None)
    require(type(stored) is dict and set(stored)==FIELDS|{"classification","status","binding","policy_readback_sha256","after_target",
        "consumed_at","completed_at","production_authorized","operational_decision","worker_action_verified","physical_recovery_verified","learn_eligible"}
        and stored==receipt and all(stored[k]==args[k] for k in FIELDS)
        and stored["classification"]=="NOVASHOP_S3_PRIVATE_EFFECT_RECEIPT" and stored["status"]=="SERVICE_UPDATE_ACCEPTED"
        and stored["binding"]==binding and stored["consumed_at"]==used["consumed_at"]
        and stored["operational_decision"]=="DENY" and all(stored[k] is False for k in ("production_authorized","worker_action_verified","physical_recovery_verified","learn_eligible")))
    expected={"classification":"LAB_POLICY_ADMISSION_CONSUMED","admission_id":aid,"admission_sha256":args["admission_sha256"],
        "binding":binding,"consumed_at":used["consumed_at"],"execution_status":"NOT_EXECUTED","production_authorized":False,
        "operational_decision":"DENY","executed_on_host":False}
    require(stored["policy_readback_sha256"]==digest(expected))
    after=stored["after_target"];validate_target(after,1,expected_oci_image=expected_oci_image)
    before=binding["target"]
    require(all(after[k]==before[k] for k in ("service_id","image","volume"))
            and after["service_version"]>before["service_version"] and after["spec_sha256"]!=before["spec_sha256"])
    done=datetime.fromisoformat(stored["completed_at"]);consumed_at=datetime.fromisoformat(used["consumed_at"])
    require(done.utcoffset()==timezone.utc.utcoffset(None) and 0<=(done-consumed_at).total_seconds()<=60
            and read_core(rid)==run)
    return stored
