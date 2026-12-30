"""Pure NovaShop S3 receipt validators shared by Worker and Core.
No service IO, no credential use, and no authority to deploy or execute.
"""
from datetime import datetime, timezone
import hashlib
import json
import re

FIELDS={"admission_id","admission_sha256","review_id","plan_sha256"}

def require(ok):
    if not ok:raise ValueError("unverified autonomous LAB contract")

def match(value,pattern):
    return isinstance(value,str) and re.fullmatch(pattern,value) is not None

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
        require(image.split("@")[0]=="chrislusf/seaweedfs:4.54")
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

EVENTS={"workflow_execution_started","activity_task_scheduled","activity_task_started",
        "activity_task_completed","workflow_execution_completed"}

def history_valid(h,rid,receipt):
    require(type(h) is dict and set(h)=={"classification","workflow_id","activity_attempt","maximum_attempts",
            "history_event_count","history_sha256","event_ids","result","production_authorized"}
            and h["classification"]=="NOVASHOP_TEMPORAL_SERVER_HISTORY" and h["workflow_id"]==rid
            and type(h["activity_attempt"]) is int and type(h["maximum_attempts"]) is int
            and h["activity_attempt"]==h["maximum_attempts"]==1 and h["production_authorized"] is False
            and match(h["history_sha256"],r"[a-f0-9]{64}") and type(h["history_event_count"]) is int
            and 5<=h["history_event_count"]<=100 and h["result"]==receipt)
    ids=h["event_ids"]
    require(type(ids) is dict and set(ids)==EVENTS and all(type(i) is int and i>0 for i in ids.values())
            and list(ids[n] for n in ("workflow_execution_started","activity_task_scheduled","activity_task_started",
                "activity_task_completed","workflow_execution_completed"))==sorted(set(ids.values())))

