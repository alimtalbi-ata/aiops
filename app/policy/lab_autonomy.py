"""Internal Policy rule for a single disposable E17 LAB operation.

Not a public endpoint, execution capability, or substitute HITL receipt.
The service owner must provide an independently verified, freshly reloaded
admission input. The opt-in is deployment-owned, never request-owned.
"""
import hashlib
import json
import re

RULE="E17_LAB_RESET_V1"

def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()

def matches(value,pattern):
    return isinstance(value,str) and re.fullmatch(pattern,value) is not None

def evaluate_lab_admission(review_id, load_verified, *, enabled=False):
    """Classify a verified plan; never mint a grant or reserve an execution."""
    result={"classification":"LAB_AUTONOMY_POLICY_EVALUATION","rule":RULE,
            "review_id":review_id,"plan_sha256":None,"run_id":None,
            "decision":"ESCALATE","reason":"UNVERIFIED_INPUT","max_attempts":0,
            "action_authorized":False,"production_authorized":False,
            "operational_decision":"DENY"}
    if not matches(review_id,r"AI-[a-f0-9]{32}") or type(enabled) is not bool:
        return result
    try:
        admission=load_verified(review_id)
        p=admission["plan"]
        scope=p["lab_action"]
        if (admission["classification"]!="SYNTHETIC_LAB_POLICY_ADMISSION_INPUT"
                or admission["review_id"]!=review_id or p["review_id"]!=review_id
                or digest(p)!=admission["plan_sha256"]
                or admission["action_authorized"] is not False or admission["production_authorized"] is not False
                or admission["operational_decision"]!="DENY"
                or p["classification"]!="SYNTHETIC_LAB_RESOLUTION_PROPOSAL"
                or p["action_authorized"] is not False or p["production_authorized"] is not False
                or p["operational_decision"]!="DENY" or p["approval_required"] is not True
                or p["causality_established"] is not False or p["root_cause"]!="UNKNOWN"
                or not matches(p["run_id"],r"RUN-[A-F0-9]{16}")
                or not matches(p["incident_id"],r"INC-CI-INGEST-[a-f0-9]{32}")
                or not all(matches(p[k],r"[a-f0-9]{64}") for k in ("decision_sha256","review_receipt_sha256","target_context_sha256"))):
            return result
        result.update(run_id=p["run_id"],plan_sha256=admission["plan_sha256"])
        if p["state"]!="PROPOSED" or admission["decision"]!="POLICY_REVIEW_REQUIRED":
            return dict(result,reason="NO_ADMISSIBLE_PROPOSAL")
        if (type(scope) is not dict or set(scope)!={"action","resource","target_id"}
                or scope["action"]!="RESET_LAB_HTTP_DELAY" or scope["resource"]!="NODE-CI-ROOT"
                or not matches(scope["target_id"],r"[a-f0-9]{32}")
                or type(p["max_attempts"]) is not int or p["max_attempts"]!=1):
            return dict(result,reason="ACTION_NOT_ALLOWLISTED")
        evidence=p["observed_evidence"]
        if (type(evidence) is not list or not 2<=len(evidence)<=100
                or any(type(e) is not dict or set(e)!={"evidence_id","payload_hash","run_id","incident_id"}
                    or not matches(e["evidence_id"],r"EVD-[A-F0-9]{16}")
                    or not matches(e["payload_hash"],r"[a-f0-9]{64}")
                    or not matches(e["run_id"],r"RUN-[A-F0-9]{16}")
                    or not matches(e["incident_id"],r"INC-CI-INGEST-[a-f0-9]{32}") for e in evidence)
                or len({e["evidence_id"] for e in evidence})!=len(evidence)
                or len({e["run_id"] for e in evidence})!=2
                or not any(e["run_id"]==p["run_id"] and e["incident_id"]==p["incident_id"] for e in evidence)
                or any(e["run_id"]==p["run_id"] and e["incident_id"]!=p["incident_id"] for e in evidence)):
            return dict(result,reason="EVIDENCE_SCOPE_REJECTED")
        if not enabled:
            return dict(result,decision="HITL_REQUIRED",reason="LAB_RULE_DISABLED")
        return dict(result,decision="LAB_ELIGIBLE",reason="FIXED_LAB_RULE_MATCH",max_attempts=1)
    except Exception:
        return result


CAPACITY_PROFILE="CAPACITY_DISPOSABLE_LAB_V1"
CAPACITY_RULE="CAPACITY_LAB_RESTORE_V1"
CAPACITY_SCOPES={
    "CPU_SATURATION":("STOP_LAB_CPU_LOAD","NODE-CI-ENT-LINUX-PAR","LAB_BOUNDED_PROCESS_PROXY"),
    "DISK_CAPACITY":("REMOVE_LAB_FIXTURE_FILES","NODE-CI-ENT-STORAGE-PAR","LAB_LOGICAL_QUOTA"),
    "DB_CONNECTION_SATURATION":("RELEASE_LAB_CONNECTIONS","NODE-CI-ENT-DB-PAY","LAB_SIMULATED_POOL"),
}

def check_capacity_refresh(admission,now):
    """Validate a second, immutable observation reference; canonical reader checks its contents."""
    from datetime import datetime,timezone
    p=admission["plan"];o=admission["observation"];r=admission["fresh_observation"]
    if (type(r) is not dict or set(r)!={"classification","target_id","incident_type","resource",
        "original_run_id","run_id","incident_id","measured_at","probe","evidence_id","payload_hash",
        "production_authorized","operational_decision"}
        or r["classification"]!="SYNTHETIC_LAB_CAPACITY_REFRESH"
        or r["target_id"]!=o["target_id"] or r["incident_type"]!=o["incident_type"]
        or r["resource"]!=o["resource"] or r["original_run_id"]!=o["run_id"]
        or r["run_id"]==o["run_id"] or r["incident_id"]==o["incident_id"]
        or not matches(r["run_id"],r"RUN-[A-F0-9]{16}")
        or not matches(r["incident_id"],r"INC-CI-INGEST-[a-f0-9]{32}")
        or not matches(r["evidence_id"],r"EVD-[A-F0-9]{16}") or not matches(r["payload_hash"],r"[a-f0-9]{64}")
        or r["production_authorized"] is not False or r["operational_decision"]!="DENY"
        or r["probe"]!=o["probe"] or digest(r)!=p["fresh_observation_sha256"]
        or any(e["run_id"]==r["run_id"] or e["incident_id"]==r["incident_id"] or e["evidence_id"]==r["evidence_id"]
               for e in p["observed_evidence"])):
        raise ValueError("foreign refresh")
    original,measured=(datetime.fromisoformat(x) for x in (o["measured_at"],r["measured_at"]))
    if (original.utcoffset()!=timezone.utc.utcoffset(None) or measured.utcoffset()!=timezone.utc.utcoffset(None)
        or not original<measured or not 0<=(now-measured).total_seconds()<=60
        or not 0<=(now-original).total_seconds()<=300):
        raise ValueError("stale refresh")
    return r

def evaluate_capacity_admission(review_id,load_verified,*,enabled=False,now=None):
    """Candidate capacity rule; trusted live loader required, never a public gate.

    Archive observations and caller-supplied commands cannot qualify. The
    deployment-owned reader must independently load Core, Evidence, AI and
    the current target owner. No target execution is performed here.
    """
    from datetime import datetime,timezone
    result={"classification":"LAB_AUTONOMY_POLICY_EVALUATION","rule":CAPACITY_RULE,
            "profile":CAPACITY_PROFILE,"review_id":review_id,"decision":"ESCALATE",
            "reason":"UNVERIFIED_INPUT","max_attempts":0,"action_authorized":False,
            "production_authorized":False,"operational_decision":"DENY"}
    if not matches(review_id,r"AI-[a-f0-9]{32}") or type(enabled) is not bool:return result
    try:
        a=load_verified(review_id)
        p=a["plan"];o=a["observation"];scope=p["lab_action"]
        if (a["classification"]!="SYNTHETIC_LAB_CAPACITY_POLICY_INPUT"
            or a["review_id"]!=review_id or a["decision"]!="POLICY_REVIEW_REQUIRED"
            or a["action_authorized"] is not False or a["production_authorized"] is not False
            or a["operational_decision"]!="DENY" or digest(p)!=a["plan_sha256"]
            or p["classification"]!="SYNTHETIC_LAB_CAPACITY_RESOLUTION_PROPOSAL"
            or p["profile"]!=CAPACITY_PROFILE or p["review_id"]!=review_id
            or p["state"]!="PROPOSED" or p["root_cause"]!="UNKNOWN"
            or p["causality_established"] is not False or p["approval_required"] is not True
            or p["action_authorized"] is not False or p["production_authorized"] is not False
            or p["operational_decision"]!="DENY" or type(p["max_attempts"]) is not int or p["max_attempts"]!=1
            or not matches(p["run_id"],r"RUN-[A-F0-9]{16}")
            or not matches(p["incident_id"],r"INC-CI-INGEST-[a-f0-9]{32}")
            or not all(matches(p[k],r"[a-f0-9]{64}") for k in ("decision_sha256","review_receipt_sha256","target_context_sha256","observation_sha256"))
            or digest(o)!=p["observation_sha256"]):
            return result
        kind=p["incident_type"]
        action,resource,measurement=CAPACITY_SCOPES[kind]
        if (type(scope) is not dict or set(scope)!={"action","resource","target_id"}
            or (scope["action"],scope["resource"])!=(action,resource)
            or not matches(scope["target_id"],r"[a-f0-9]{32}")):return result
        if (type(o) is not dict or set(o)!={"classification","incident_type","measurement_classification",
            "target_id","resource","run_id","incident_id","phase","measured_at","probe",
            "production_authorized","operational_decision"}
            or o["classification"]!="SYNTHETIC_LAB_CAPACITY_LIVE_OBSERVATION"
            or o["incident_type"]!=kind or o["measurement_classification"]!=measurement
            or o["target_id"]!=scope["target_id"] or o["resource"]!=resource
            or o["run_id"]!=p["run_id"] or o["incident_id"]!=p["incident_id"]
            or o["phase"]!="FAULT" or o["production_authorized"] is not False
            or o["operational_decision"]!="DENY"):return result
        measured=datetime.fromisoformat(o["measured_at"])
        current=datetime.now(timezone.utc) if now is None else now
        if measured.utcoffset()!=timezone.utc.utcoffset(None) or current.utcoffset() is None:return result
        if "fresh_observation" in a or "fresh_observation_sha256" in p:
            check_capacity_refresh(a,current)
        elif not 0<=(current-measured).total_seconds()<=60:return result
        probe=o["probe"]
        if kind=="CPU_SATURATION":
            fault=type(probe) is dict and set(probe)=={"load_process_active"} and probe["load_process_active"] is True
        elif kind=="DISK_CAPACITY":
            fault=type(probe) is dict and set(probe)=={"used_bytes","free_bytes","quota_bytes"} and all(type(v) is int for v in probe.values()) and probe=={"used_bytes":61440,"free_bytes":4096,"quota_bytes":65536}
        else:
            fault=type(probe) is dict and set(probe)=={"active_connections","query_ok"} and type(probe["active_connections"]) is int and probe["active_connections"]==3 and probe["query_ok"] is False
        if not fault:return dict(result,reason="NO_CURRENT_FAULT")
        evidence=p["observed_evidence"]
        if (type(evidence) is not list or not 2<=len(evidence)<=100
            or any(type(e) is not dict or set(e)!={"evidence_id","payload_hash","run_id","incident_id"}
                or not matches(e["evidence_id"],r"EVD-[A-F0-9]{16}")
                or not matches(e["payload_hash"],r"[a-f0-9]{64}")
                or not matches(e["run_id"],r"RUN-[A-F0-9]{16}")
                or not matches(e["incident_id"],r"INC-CI-INGEST-[a-f0-9]{32}") for e in evidence)
            or len({e["evidence_id"] for e in evidence})!=len(evidence)
            or not 2<=len({e["run_id"] for e in evidence})<=5):return result
        target=[e for e in evidence if e["run_id"]==p["run_id"]]
        if (not target or any(e["incident_id"]!=p["incident_id"] for e in target)
            or any(e["incident_id"]==p["incident_id"] for e in evidence if e["run_id"]!=p["run_id"])):return result
        refs=sorted(({"evidence_id":e["evidence_id"],"payload_hash":e["payload_hash"]} for e in target),key=lambda x:x["evidence_id"])
        if digest([p["incident_id"],p["run_id"],refs])!=p["target_context_sha256"]:return result
        result.update(run_id=p["run_id"],plan_sha256=a["plan_sha256"])
        if not enabled:return dict(result,decision="HITL_REQUIRED",reason="LAB_RULE_DISABLED")
        return dict(result,decision="LAB_ELIGIBLE",reason="FIXED_CAPACITY_LAB_RULE_MATCH",max_attempts=1)
    except Exception:return result
