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


# Separate candidate contract: never widen the E17 HTTP action validator.
# No workflow registration, admission issuance, or target execution here.
CAPACITY_PROFILE="CAPACITY_DISPOSABLE_LAB_V1"
CAPACITY_RULE="CAPACITY_LAB_RESTORE_V1"
CAPACITY_SCOPES={
    "CPU_SATURATION":("STOP_LAB_CPU_LOAD","NODE-CI-ENT-LINUX-PAR"),
    "DISK_CAPACITY":("REMOVE_LAB_FIXTURE_FILES","NODE-CI-ENT-STORAGE-PAR"),
    "DB_CONNECTION_SATURATION":("RELEASE_LAB_CONNECTIONS","NODE-CI-ENT-DB-PAY"),
}

def validate_capacity_binding(binding,run,args):
    """Check a server-owned, independently read Policy binding against Core."""
    validate_admission(args)
    require(type(binding) is dict and set(binding)=={
        "review_id","run_id","incident_id","workflow_id","plan_sha256",
        "context_sha256","lab_action","rule","max_attempts","incident_type","profile"})
    require(run["mode"]=="DEMO" and run["scenario_id"]=="CI-INGEST" and run["status"]=="CREATED"
        and match(run["run_id"],r"RUN-[A-F0-9]{16}") and match(run["incident_id"],r"INC-CI-INGEST-[a-f0-9]{32}"))
    require(binding["review_id"]==args["review_id"] and binding["plan_sha256"]==args["plan_sha256"]
        and binding["run_id"]==binding["workflow_id"]==run["run_id"]
        and binding["incident_id"]==run["incident_id"]
        and binding["rule"]==CAPACITY_RULE and binding["profile"]==CAPACITY_PROFILE
        and type(binding["max_attempts"]) is int and binding["max_attempts"]==1
        and match(binding["context_sha256"],r"[a-f0-9]{64}"))
    scope=binding["lab_action"]
    kind=binding["incident_type"]
    require(type(kind) is str and kind in CAPACITY_SCOPES and type(scope) is dict
        and set(scope)=={"action","resource","target_id"}
        and (scope["action"],scope["resource"])==CAPACITY_SCOPES[kind]
        and match(scope["target_id"],r"[a-f0-9]{32}"))

def validate_capacity_consumption(run,args,consumed):
    """Validate independently read Policy consumption before mutation."""
    validate_admission(args)
    require(type(consumed) is dict and set(consumed)=={
        "classification","admission_id","admission_sha256","binding","consumed_at",
        "execution_status","production_authorized","operational_decision","executed_on_host"}
        and consumed["classification"]=="LAB_POLICY_ADMISSION_CONSUMED"
        and consumed["admission_id"]==args["admission_id"]
        and consumed["admission_sha256"]==args["admission_sha256"]
        and consumed["execution_status"]=="NOT_EXECUTED"
        and consumed["production_authorized"] is False and consumed["executed_on_host"] is False
        and consumed["operational_decision"]=="DENY")
    validate_capacity_binding(consumed["binding"],run,args)
    used=datetime.fromisoformat(consumed["consumed_at"])
    require(used.utcoffset()==timezone.utc.utcoffset(None))

def validate_capacity_result(receipt,run,args,consumed):
    """Validate action completion, not recovery. Trusted Policy readback required."""
    import hashlib,json
    def digest(value):
        return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()
    validate_capacity_consumption(run,args,consumed)
    require(type(receipt) is dict and set(receipt)==FIELDS|{
        "classification","status","receipt_id","binding","consumed_at","completed_at",
        "policy_readback_sha256","production_authorized","operational_decision","executed_on_host"}
        and all(receipt[k]==args[k] for k in FIELDS)
        and receipt["classification"]=="SYNTHETIC_LAB_CAPACITY_ACTION_RECEIPT"
        and receipt["status"]=="FIXTURE_ACTION_COMPLETED"
        and match(receipt["receipt_id"],r"ACT-[a-f0-9]{32}")
        and receipt["binding"]==consumed["binding"]
        and receipt["consumed_at"]==consumed["consumed_at"]
        and receipt["policy_readback_sha256"]==digest(consumed)
        and receipt["production_authorized"] is False and receipt["executed_on_host"] is False
        and receipt["operational_decision"]=="DENY")
    used,done=(datetime.fromisoformat(receipt[k]) for k in ("consumed_at","completed_at"))
    require(used.utcoffset()==done.utcoffset()==timezone.utc.utcoffset(None)
        and 0<=(done-used).total_seconds()<=60)

CAPACITY_WORKFLOW="CapacityAutonomousRecoveryWorkflow"
CAPACITY_ACTIVITY="v3_capacity_autonomous_restore"


# E32 private input validation only. Never register or invoke an activity here.
DEPENDENCY_PROFILE="E32_DISPOSABLE_DEPENDENCY_LAB_V1"
DEPENDENCY_SCOPES={
    "CACHE_CONNECTION_FAILURE":("RESTORE_LAB_CACHE_PROXY","NODE-CI-ENT-CACHE-PAY"),
    "BROKER_CONSUMER_FAILURE":("RESUME_LAB_BROKER_PROXY","NODE-CI-ENT-QUEUE-CRM"),
}

def validate_dependency_plan(run,args,prepared):
    """Validate immutable Core and owner identity before consuming Policy."""
    import hashlib,json
    require(type(args) is dict and set(args)==FIELDS
            and match(args["admission_id"],r"LAB-[a-f0-9]{32}")
            and match(args["review_id"],r"PAI-[a-f0-9]{32}")
            and all(match(args[k],r"[a-f0-9]{64}") for k in ("admission_sha256","plan_sha256")))
    require(type(run) is dict and run.get("mode")=="DEMO" and run.get("scenario_id")=="CI-INGEST"
            and run.get("status")=="CREATED" and match(run.get("run_id"),r"RUN-[A-F0-9]{16}")
            and match(run.get("incident_id"),r"INC-CI-INGEST-[a-f0-9]{32}"))
    require(type(prepared) is dict and set(prepared)=={
        "classification","review_id","run_id","incident_id","target_id","binding_sha256",
        "receipt_sha256","observation_sha256","deadline_monotonic_ns","max_attempts",
        "action_authorized","production_authorized","operational_decision"}
        and prepared["classification"]=="E32_PRIVATE_ADMISSION_INPUT_ONLY"
        and prepared["review_id"]==args["review_id"] and prepared["run_id"]==run["run_id"]
        and prepared["incident_id"]==run["incident_id"] and match(prepared["target_id"],r"[a-f0-9]{32}")
        and all(match(prepared[k],r"[a-f0-9]{64}") for k in ("binding_sha256","receipt_sha256","observation_sha256"))
        and type(prepared["deadline_monotonic_ns"]) is int and prepared["deadline_monotonic_ns"]>0
        and type(prepared["max_attempts"]) is int and prepared["max_attempts"]==0
        and prepared["action_authorized"] is False and prepared["production_authorized"] is False
        and prepared["operational_decision"]=="DENY")
    require(hashlib.sha256(json.dumps(prepared,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()==args["plan_sha256"])


def _validate_dependency_policy_receipt(run,args,receipt,prepared,kind,classification):
    validate_dependency_plan(run,args,prepared)
    require(type(receipt) is dict and set(receipt)=={
        "classification","admission_id","admission_sha256","binding","consumed_at",
        "execution_status","production_authorized","operational_decision","executed_on_host"}
        and receipt["classification"]==classification
        and receipt["admission_id"]==args["admission_id"] and receipt["admission_sha256"]==args["admission_sha256"]
        and receipt["execution_status"]=="NOT_EXECUTED" and receipt["production_authorized"] is False
        and receipt["executed_on_host"] is False and receipt["operational_decision"]=="DENY")
    binding=receipt["binding"]
    require(type(kind) is str and kind in DEPENDENCY_SCOPES)
    action,resource=DEPENDENCY_SCOPES[kind]
    expected={"review_id":args["review_id"],"run_id":run["run_id"],"incident_id":run["incident_id"],
        "workflow_id":run["run_id"],"plan_sha256":args["plan_sha256"],"context_sha256":prepared["binding_sha256"],
        "review_receipt_sha256":prepared["receipt_sha256"],"observation_sha256":prepared["observation_sha256"],
        "deadline_monotonic_ns":prepared["deadline_monotonic_ns"],
        "lab_action":{"action":action,"resource":resource,"target_id":prepared["target_id"]},
        "rule":DEPENDENCY_PROFILE,"profile":DEPENDENCY_PROFILE,"incident_type":kind,"max_attempts":1}
    require(type(binding) is dict and binding==expected and type(binding["max_attempts"]) is int
            and type(binding["deadline_monotonic_ns"]) is int)


def validate_dependency_issuance(run,args,receipt,prepared,kind):
    """Match the pending plan only. This never permits a fixture effect."""
    _validate_dependency_policy_receipt(run,args,receipt,prepared,kind,"E32_CACHE_POLICY_ISSUED_ONLY")
    require(receipt["consumed_at"] is None)


def validate_dependency_consumption(run,args,consumed,prepared,kind):
    """Match independent Core, Policy and owner; the owner checks live freshness."""
    _validate_dependency_policy_receipt(run,args,consumed,prepared,kind,"LAB_POLICY_ADMISSION_CONSUMED")
    require(type(consumed["consumed_at"]) is str)
    used=datetime.fromisoformat(consumed["consumed_at"])
    require(used.utcoffset()==timezone.utc.utcoffset(None))


def validate_dependency_result(receipt,run,args,consumed,prepared,kind):
    """Validate a completed local E32 fixture receipt, not recovery.

    The caller must independently read Policy consumption and the persisted
    action receipt. Owner freshness is enforced before the action, not by
    replaying a historical monotonic deadline here. This contract does not
    qualify a Temporal activity, physical recovery, or Learn.
    """
    import hashlib,json
    validate_dependency_consumption(run,args,consumed,prepared,kind)
    require(type(receipt) is dict and set(receipt)==FIELDS|{
        "classification","status","binding","policy_readback_sha256",
        "consumed_at","completed_at","worker_action_verified","learn_eligible",
        "production_authorized","executed_on_host","operational_decision"}
        and all(receipt[k]==args[k] for k in FIELDS)
        and receipt["classification"]=="SYNTHETIC_E32_LOCAL_FIXTURE_ACTION"
        and receipt["status"]=="FIXTURE_ACTION_COMPLETED"
        and receipt["binding"]==consumed["binding"]
        and type(receipt["binding"]["max_attempts"]) is int
        and type(receipt["binding"]["deadline_monotonic_ns"]) is int
        and receipt["consumed_at"]==consumed["consumed_at"]
        and receipt["worker_action_verified"] is False
        and receipt["learn_eligible"] is False
        and receipt["production_authorized"] is False
        and receipt["executed_on_host"] is False
        and receipt["operational_decision"]=="DENY")
    digest=hashlib.sha256(json.dumps(consumed,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()
    require(receipt["policy_readback_sha256"]==digest)
    require(type(receipt["completed_at"]) is str)
    used,done=(datetime.fromisoformat(receipt[k]) for k in ("consumed_at","completed_at"))
    require(used.utcoffset()==done.utcoffset()==timezone.utc.utcoffset(None)
            and 0<=(done-used).total_seconds()<=60)


# Enterprise proxy contract: deliberately separate from E17, capacity and E32.
# No activity registration or executable endpoint is introduced by this module.
ENTERPRISE_PROXY_PROFILE="ENTERPRISE_DISPOSABLE_PROXY_LAB_V1"
ENTERPRISE_PROXY_SCOPES={
    "NETWORK_PACKET_LOSS":("RESTORE_LAB_UDP_ECHO_PROXY","NODE-CI-ENT-NET-PAR"),
    "VCENTER_API_DOWN":("RESTORE_LAB_HTTP_MANAGEMENT_PROXY","NODE-CI-ENT-ESXI-PAR"),
    "NAS_PROTOCOL_UNAVAILABLE":("RESTORE_LAB_FILE_READ_PROXY","NODE-CI-ENT-NAS-LYO"),
}

def validate_enterprise_proxy_consumption(run,args,consumed,prepared):
    """Match independently loaded owner, Core and Policy inputs, not authority.
    
    The owner must enforce the original monotonic deadline at the actual effect.
    No command, endpoint, path or caller-selected action may enter this contract.
    """
    import hashlib,json
    require(type(args) is dict and set(args)==FIELDS
            and match(args["admission_id"],r"LAB-[a-f0-9]{32}")
            and match(args["review_id"],r"EPAI-[a-f0-9]{32}")
            and all(match(args[k],r"[a-f0-9]{64}") for k in ("admission_sha256","plan_sha256")))
    require(type(run) is dict and run.get("mode")=="DEMO" and run.get("scenario_id")=="CI-INGEST"
            and run.get("status")=="CREATED" and match(run.get("run_id"),r"RUN-[A-F0-9]{16}")
            and match(run.get("incident_id"),r"INC-CI-INGEST-[a-f0-9]{32}"))
    require(type(prepared) is dict and set(prepared)=={
        "classification","profile","review_id","run_id","incident_id","target_id","owner_id",
        "incident_type","lab_action","binding_sha256","receipt_sha256","observation_sha256",
        "deadline_monotonic_ns","max_attempts","action_authorized","production_authorized","operational_decision"}
        and prepared["classification"]=="ENTERPRISE_PROXY_PRIVATE_ADMISSION_INPUT_ONLY"
        and prepared["profile"]==ENTERPRISE_PROXY_PROFILE
        and prepared["review_id"]==args["review_id"] and prepared["run_id"]==run["run_id"]
        and prepared["incident_id"]==run["incident_id"]
        and all(match(prepared[k],r"[a-f0-9]{32}") for k in ("target_id","owner_id"))
        and all(match(prepared[k],r"[a-f0-9]{64}") for k in ("binding_sha256","receipt_sha256","observation_sha256"))
        and type(prepared["deadline_monotonic_ns"]) is int and prepared["deadline_monotonic_ns"]>0
        and type(prepared["max_attempts"]) is int and prepared["max_attempts"]==0
        and prepared["action_authorized"] is False and prepared["production_authorized"] is False
        and prepared["operational_decision"]=="DENY")
    kind=prepared["incident_type"]
    require(type(kind) is str and kind in ENTERPRISE_PROXY_SCOPES)
    action,resource=ENTERPRISE_PROXY_SCOPES[kind]
    scope={"action":action,"resource":resource,"target_id":prepared["target_id"]}
    require(type(prepared["lab_action"]) is dict and prepared["lab_action"]==scope)
    require(hashlib.sha256(json.dumps(prepared,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()==args["plan_sha256"])
    require(type(consumed) is dict and set(consumed)=={
        "classification","admission_id","admission_sha256","binding","consumed_at",
        "execution_status","production_authorized","operational_decision","executed_on_host"}
        and consumed["classification"]=="LAB_POLICY_ADMISSION_CONSUMED"
        and consumed["admission_id"]==args["admission_id"]
        and consumed["admission_sha256"]==args["admission_sha256"]
        and consumed["execution_status"]=="NOT_EXECUTED"
        and consumed["production_authorized"] is False and consumed["executed_on_host"] is False
        and consumed["operational_decision"]=="DENY")
    expected={"review_id":args["review_id"],"run_id":run["run_id"],"incident_id":run["incident_id"],
        "workflow_id":run["run_id"],"plan_sha256":args["plan_sha256"],"context_sha256":prepared["binding_sha256"],
        "review_receipt_sha256":prepared["receipt_sha256"],"observation_sha256":prepared["observation_sha256"],
        "owner_id":prepared["owner_id"],"deadline_monotonic_ns":prepared["deadline_monotonic_ns"],
        "lab_action":scope,"rule":ENTERPRISE_PROXY_PROFILE,"profile":ENTERPRISE_PROXY_PROFILE,
        "incident_type":kind,"max_attempts":1}
    binding=consumed["binding"]
    require(type(binding) is dict and binding==expected and type(binding["max_attempts"]) is int
            and type(binding["deadline_monotonic_ns"]) is int)
    require(type(consumed["consumed_at"]) is str)
    used=datetime.fromisoformat(consumed["consumed_at"])
    require(used.utcoffset()==timezone.utc.utcoffset(None))


def validate_n8n_enterprise_consumption(run,args,consumed,prepared,authorization):
    """Private n8n E33 binding check. No activity registration or authority.

    All inputs except args come from deployment-owned readers. The live
    owner must additionally fence the physical effect and recheck freshness.
    """
    import hashlib,json
    def sha(v):
        return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()
    require(type(args) is dict and set(args)==FIELDS
            and match(args["admission_id"],r"LAB-[a-f0-9]{32}")
            and match(args["review_id"],r"N8N-[a-f0-9]{32}")
            and all(match(args[k],r"[a-f0-9]{64}") for k in ("admission_sha256","plan_sha256")))
    require(type(run) is dict and run.get("classification")=="V3_N8N_CANONICAL_MEASURED_HANDOFF_ONLY"
            and run.get("mode")=="DEMO" and run.get("scenario_id")=="N8N-SYNTHETIC-INTAKE"
            and run.get("core_status")=="CREATED" and run.get("source")=="n8n-lab"
            and run.get("synthetic") is True and run.get("production_authorized") is False
            and run.get("action_authorized") is False and run.get("execution_submitted") is False
            and run.get("operational_decision")=="DENY"
            and match(run.get("run_id"),r"RUN-[A-F0-9]{16}"))
    require(type(prepared) is dict and set(prepared)=={
        "classification","profile","run_id","incident_id","target_id","owner_id",
        "incident_type","lab_action","review_record_sha256","evidence_record_sha256",
        "binding_sha256","observation_sha256","deadline_monotonic_ns","max_attempts",
        "action_authorized","production_authorized","operational_decision"}
        and prepared["classification"]=="N8N_ENTERPRISE_PROXY_PRIVATE_PREFLIGHT_ONLY"
        and prepared["profile"]==ENTERPRISE_PROXY_PROFILE
        and prepared["run_id"]==run["run_id"] and prepared["incident_id"]==run["incident_id"]
        and prepared["incident_type"]==run["family"] and run["family"] in ENTERPRISE_PROXY_SCOPES
        and match(run["incident_id"],r"INC-N8N-LAB-"+run["family"]+r"-[A-Z0-9]{1,32}")
        and all(match(prepared[k],r"[a-f0-9]{32}") for k in ("target_id","owner_id"))
        and all(match(prepared[k],r"[a-f0-9]{64}") for k in ("review_record_sha256","evidence_record_sha256","binding_sha256","observation_sha256"))
        and type(prepared["deadline_monotonic_ns"]) is int and prepared["deadline_monotonic_ns"]>0
        and type(prepared["max_attempts"]) is int and prepared["max_attempts"]==0
        and prepared["action_authorized"] is False and prepared["production_authorized"] is False
        and prepared["operational_decision"]=="DENY"
        and args["review_id"]=="N8N-"+sha([run["run_id"],prepared["review_record_sha256"]])[:32]
        and sha(prepared)==args["plan_sha256"])
    action,resource=ENTERPRISE_PROXY_SCOPES[run["family"]]
    scope={"action":action,"resource":resource,"target_id":prepared["target_id"]}
    require(prepared["lab_action"]==scope)
    auth={"classification":"VERIFIED_N8N_LAB_AUTHORIZATION_ONLY",
          "review_id":args["review_id"],"run_id":run["run_id"],"plan_sha256":args["plan_sha256"],
          "decision":"APPROVED_LAB_ONLY","production_authorized":False}
    require(type(authorization) is dict and authorization==dict(auth,authorization_sha256=sha(auth))
            and authorization["production_authorized"] is False)
    require(type(consumed) is dict and set(consumed)=={
        "classification","admission_id","admission_sha256","binding","consumed_at",
        "execution_status","production_authorized","operational_decision","executed_on_host"}
        and consumed["classification"]=="LAB_POLICY_ADMISSION_CONSUMED"
        and consumed["admission_id"]==args["admission_id"]
        and consumed["admission_sha256"]==args["admission_sha256"]
        and consumed["execution_status"]=="NOT_EXECUTED"
        and consumed["production_authorized"] is False and consumed["executed_on_host"] is False
        and consumed["operational_decision"]=="DENY")
    expected={"review_id":args["review_id"],"run_id":run["run_id"],"incident_id":run["incident_id"],
        "workflow_id":run["run_id"],"plan_sha256":args["plan_sha256"],
        "context_sha256":prepared["binding_sha256"],"review_receipt_sha256":prepared["review_record_sha256"],
        "evidence_record_sha256":prepared["evidence_record_sha256"],"observation_sha256":prepared["observation_sha256"],
        "owner_id":prepared["owner_id"],"authorization_sha256":authorization["authorization_sha256"],
        "deadline_monotonic_ns":prepared["deadline_monotonic_ns"],"lab_action":scope,
        "rule":ENTERPRISE_PROXY_PROFILE,"profile":ENTERPRISE_PROXY_PROFILE,
        "incident_type":run["family"],"max_attempts":1}
    binding=consumed["binding"]
    require(type(binding) is dict and binding==expected and type(binding["max_attempts"]) is int
            and type(binding["deadline_monotonic_ns"]) is int)
    require(type(consumed["consumed_at"]) is str)
    used=datetime.fromisoformat(consumed["consumed_at"])
    require(used.utcoffset()==timezone.utc.utcoffset(None))
