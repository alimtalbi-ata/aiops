"""Fixed autonomous E17 workflow contract, separate from HITL."""
from datetime import datetime, timezone
import re

PROFILE="E17_DISPOSABLE_LAB_V1"
WORKFLOW="E17AutonomousRecoveryWorkflow"
ACTIVITY="v3_e17_autonomous_reset"
FIELDS={"admission_id","admission_sha256","review_id","plan_sha256"}

def require(ok):
    if not ok:raise ValueError("unverified autonomous LAB contract")

def match(value,pattern):
    return isinstance(value,str) and re.fullmatch(pattern,value) is not None

def validate_admission(args):
    require(type(args) is dict and set(args)==FIELDS
            and match(args["admission_id"],r"LAB-[a-f0-9]{32}")
            and match(args["review_id"],r"AI-[a-f0-9]{32}")
            and all(match(args[k],r"[a-f0-9]{64}") for k in ("admission_sha256","plan_sha256")))

def validate_result(receipt,run,args):
    validate_admission(args)
    require(type(receipt) is dict and set(receipt)==FIELDS|{"classification","status","receipt_id","binding",
        "consumed_at","completed_at","production_authorized","operational_decision","executed_on_host"}
        and all(receipt[k]==args[k] for k in FIELDS)
        and receipt["classification"]=="SYNTHETIC_LAB_AUTONOMOUS_ACTION_RECEIPT"
        and receipt["status"]=="SIMULATED" and match(receipt["receipt_id"],r"ACT-[a-f0-9]{32}")
        and receipt["production_authorized"] is False and receipt["executed_on_host"] is False
        and receipt["operational_decision"]=="DENY")
    require(run["mode"]=="DEMO" and run["scenario_id"]=="CI-INGEST" and run["status"]=="CREATED"
        and match(run["run_id"],r"RUN-[A-F0-9]{16}") and match(run["incident_id"],r"INC-CI-INGEST-[a-f0-9]{32}"))
    b=receipt["binding"]
    require(type(b) is dict and set(b)=={"review_id","run_id","incident_id","workflow_id","plan_sha256",
          "context_sha256","lab_action","rule","max_attempts"}
        and b["review_id"]==args["review_id"] and b["plan_sha256"]==args["plan_sha256"]
        and b["run_id"]==b["workflow_id"]==run["run_id"] and b["incident_id"]==run["incident_id"]
        and b["rule"]=="E17_LAB_RESET_V1" and type(b["max_attempts"]) is int and b["max_attempts"]==1
        and match(b["context_sha256"],r"[a-f0-9]{64}"))
    scope=b["lab_action"]
    require(type(scope) is dict and set(scope)=={"action","resource","target_id"}
        and scope["action"]=="RESET_LAB_HTTP_DELAY" and scope["resource"]=="NODE-CI-ROOT"
        and match(scope["target_id"],r"[a-f0-9]{32}"))
    used,done=(datetime.fromisoformat(receipt[k]) for k in ("consumed_at","completed_at"))
    require(used.utcoffset()==done.utcoffset()==timezone.utc.utcoffset(None)
            and 0<=(done-used).total_seconds()<=60)
