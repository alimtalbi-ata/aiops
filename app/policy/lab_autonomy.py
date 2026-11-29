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
