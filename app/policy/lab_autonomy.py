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

# E32 intentionally does not reuse the capacity admission rule: a single
# dependency Run has a different observation contract and no Worker authority.
DEPENDENCY_PREFLIGHT_SCOPES={
    "CACHE_CONNECTION_FAILURE": "NODE-CI-ENT-CACHE-PAY",
    "BROKER_CONSUMER_FAILURE": "NODE-CI-ENT-QUEUE-CRM",
}

def evaluate_dependency_preflight(review_id,load_verified):
    """Pure read-only check of a deployment-owned current observation.

    This is not an admission endpoint or a Policy grant. The trusted loader
    must independently verify Core/Evidence/ledger and the live owner using
    its monotonic clock. No caller-supplied commands, endpoints or probes.
    """
    result={"classification":"LAB_DEPENDENCY_POLICY_PREFLIGHT_E32","review_id":review_id,
            "decision":"ESCALATE","reason":"UNVERIFIED_INPUT","max_attempts":0,
            "action_authorized":False,"production_authorized":False,"operational_decision":"DENY"}
    if not matches(review_id,r"PAI-[a-f0-9]{32}") or not callable(load_verified):return result
    try:
        snapshot=load_verified(review_id)
        if type(snapshot) is not dict or set(snapshot)!={"record","live"}:return result
        r=snapshot["record"]; b=r["binding"]; a=r["assessment"]; live=snapshot["live"]
        if (r["review_id"]!=review_id or r["receipt_persisted"] is not True
            or not matches(r["receipt_sha256"],r"[a-f0-9]{64}")
            or r["operational_decision"]!="DENY"
            or any(r[k] is not False for k in ("live_freshness_attested","action_authorized","production_authorized"))
            or b["classification"]!="SYNTHETIC_E32_REVIEW_EVIDENCE_BINDING"
            or b["binding_sha256"]!=digest({k:v for k,v in b.items() if k!="binding_sha256"})
            or b["review_sha256"]!=a["review_sha256"]
            or a["review_sha256"]!=digest({k:v for k,v in a.items() if k!="review_sha256"})
            or a["classification"]!="SYNTHETIC_DEPENDENCY_PREACTION_MODEL_REVIEW"
            or b["observation_sha256"]!=a["observation_sha256"]
            or not matches(b["observation_sha256"],r"[a-f0-9]{64}")
            or not matches(b["run_id"],r"RUN-[A-F0-9]{16}")
            or not matches(b["incident_id"],r"INC-CI-INGEST-[a-f0-9]{32}")
            or review_id!="PAI-"+digest([b["run_id"],b["review_sha256"]])[:32]
            or b["root_cause"]!="UNKNOWN" or a["root_cause"]!="UNKNOWN" or a["confidence"] is not None
            or b["operational_decision"]!="DENY" or a["operational_decision"]!="DENY"
            or any(b[k] is not False for k in ("review_persisted","live_freshness_attested","action_authorized",
                  "production_authorized","worker_action_verified","learn_eligible"))
            or any(a[k] is not False for k in ("persisted_evidence","causality_established","model_independence_attested",
                  "worker_action_verified","learn_eligible","action_authorized","production_authorized"))):
            return result
        kind=a["incident_type"];resource=DEPENDENCY_PREFLIGHT_SCOPES[kind]
        if (a["resource"]!=resource or not matches(a["target_id"],r"[a-f0-9]{32}")
            or a["target_id"]!=b["target_id"] or b["state"]!=a["state"]):return result
        refs=b["bindings"]
        aliases=["O001","O002","O003"]
        if (type(refs) is not dict or set(refs)!=set(aliases)
            or any(type(v) is not dict or set(v)!={"evidence_id","payload_hash"}
                   or not matches(v["evidence_id"],r"EVD-[A-F0-9]{16}")
                   or not matches(v["payload_hash"],r"[a-f0-9]{64}") for v in refs.values())
            or len({v["evidence_id"] for v in refs.values()})!=3
            or set(a["observation_aliases"])!=set(aliases)
            or any(not matches(v,r"[a-f0-9]{64}") for v in a["observation_aliases"].values())):return result
        if (type(live) is not dict or set(live)!={"classification","incident_type","resource","target_id",
                "observation_sha256","fresh_probe","action_authorized","production_authorized","operational_decision"}
            or live["classification"]!="SYNTHETIC_DEPENDENCY_REVIEW_INPUT_ONLY"
            or any(live[k]!=a[k] for k in ("incident_type","resource","target_id","observation_sha256"))
            or live["action_authorized"] is not False or live["production_authorized"] is not False
            or live["operational_decision"]!="DENY"):return result
        probe=live["fresh_probe"]
        if (type(probe) is not dict or set(probe)!={"samples","successes","failures"}
            or type(probe["successes"]) is not int or probe["successes"]!=0
            or type(probe["failures"]) is not int or probe["failures"]!=5
            or type(probe["samples"]) is not list or len(probe["samples"])!=5
            or any(type(s) is not dict or set(s)!={"status","elapsed_ns"} or s["status"]!="UNAVAILABLE"
                   or type(s["elapsed_ns"]) is not int or not 0<s["elapsed_ns"]<=60_000_000_000 for s in probe["samples"])):
            return dict(result,reason="NO_CURRENT_FAULT")
        if a["state"]!="OBSERVATION_SUPPORTED":return dict(result,reason="ADVISORY_NOT_SUPPORTED")
        calls=a["invocations"]
        if (type(calls) is not list or len(calls)!=2
            or [c["role"] for c in calls]!=["ANALYST","CRITIC"]
            or any(c["status"]!="VALIDATED" or c["prompt_version"]!="E32_V1"
                   or type(c["request_count"]) is not int or c["request_count"]!=1
                   or type(c["retry_count"]) is not int or c["retry_count"]!=0 for c in calls)
            or calls[0]["model"]==calls[1]["model"]
            or a["analyst"]!={"candidate_id":"C001","observation_aliases":aliases,"verdict":"SELECT_CANDIDATE"}
            or a["critic"]!={"candidate_id":"C001","observation_aliases":aliases,"verdict":"AGREE_CANDIDATE"}):return result
        return dict(result,decision="PREFLIGHT_PASSED",reason="CURRENT_OWNED_FAULT_AND_BOUND_REVIEW",
                    run_id=b["run_id"],incident_id=b["incident_id"],target_id=b["target_id"],
                    binding_sha256=b["binding_sha256"],receipt_sha256=r["receipt_sha256"])
    except Exception:return result
