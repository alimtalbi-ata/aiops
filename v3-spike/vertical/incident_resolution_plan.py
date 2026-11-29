"""Read-only, evidence-bound LAB resolution proposal. Not execution or Policy authority.

Only server-owned freshly verified historical context and a target owner's scoped
lookup may be supplied. Existing E17 still requires its genuine HITL receipt.
No model-provided commands, URLs, credentials, targets or permissions.
"""
from datetime import datetime, timezone
import re
from enterprise_context import digest
from historical_analyst_critic import assess
from evidence_retrieval import index_references
from hitl_demo import DurableApprovalGate

MAX_REVIEW_AGE_SECONDS = 300

def propose(ledger, review_id, history, target):
    """Build a bounded proposal, or reject without any mutation or execution.

    The caller must reload history and target via trusted service boundaries.
    Policy must independently revalidate the proposal before any admission.
    """
    saved=ledger.read_decision(review_id)
    receipt=ledger.read(review_id)
    d=saved["decision"]
    r=receipt["record"]
    if (digest(d)!=saved["decision_sha256"] or d["receipt_sha256"]!=receipt["receipt_sha256"]
            or d["review_id"]!=review_id or r["review_id"]!=review_id
            or d["context_sha256"]!=r["context_sha256"] or d["state"]!=r["state"]
            or d["run_ids"]!=r["run_ids"] or d["action_authorized"] is not False
            or d["production_authorized"] is not False or d["operational_decision"]!="DENY"):
        raise ValueError("unbound advisory handoff")
    age=(datetime.now(timezone.utc)-datetime.fromisoformat(r["recorded_at"])).total_seconds()
    if not 0<=age<=MAX_REVIEW_AGE_SECONDS:
        raise ValueError("expired review")
    baseline=assess(history)["analyst"]
    if (baseline["correlation_sha256"]!=r["correlation_sha256"] or sorted(baseline["run_ids"])!=r["run_ids"]
            or baseline["candidates_truncated"]):
        raise ValueError("stale or partial historical context")
    if (type(target) is not dict or set(target)!={"run_id","incident_id","mode","evidence","lab_action"}
            or target["mode"]!="DEMO" or not isinstance(target["run_id"],str)
            or not re.fullmatch(r"RUN-[A-F0-9]{16}",target["run_id"])
            or target["run_id"] not in r["run_ids"] or not isinstance(target["incident_id"],str)
            or not re.fullmatch(r"INC-CI-INGEST-[a-f0-9]{32}",target["incident_id"])):
        raise ValueError("invalid active LAB target")
    scope=DurableApprovalGate.action_scope(target["lab_action"])
    if scope is None:raise ValueError("missing target scope")
    refs=index_references(target["evidence"])
    if not refs:raise ValueError("no current evidence")
    binding=DurableApprovalGate.binding(target["incident_id"],target["run_id"],target["evidence"])
    result={"classification":"SYNTHETIC_LAB_RESOLUTION_PROPOSAL","review_id":review_id,
            "decision_sha256":saved["decision_sha256"],"review_receipt_sha256":receipt["receipt_sha256"],
            "run_id":target["run_id"],"incident_id":target["incident_id"],"target_context_sha256":binding,
            "state":"ESCALATE","reason":"NO_AGREED_CANDIDATE","candidate_id":None,
            "lab_action":None,"observed_evidence":[],"max_attempts":0,
            "root_cause":"UNKNOWN","causality_established":False,"action_authorized":False,
            "production_authorized":False,"operational_decision":"DENY","approval_required":True}
    if d["state"]!="CANDIDATE_ONLY":
        return {"plan":result,"plan_sha256":digest(result)}
    a,c=d["analyst"],d["critic"]
    if (not a or not c or a["verdict"]!="SELECT_CANDIDATE" or c["verdict"]!="AGREE_CANDIDATE"
            or a["candidate_id"]!=c["candidate_id"] or a["evidence_ids"]!=c["evidence_ids"]):
        raise ValueError("inconsistent agreed review")
    h=[x for x in baseline["hypotheses"] if x["hypothesis_id"]==a["candidate_id"]]
    if len(h)!=1:raise ValueError("candidate no longer present")
    h=h[0]
    observed=h["dependent_evidence"]+h["dependency_evidence"]
    expected=sorted(({k:x[k] for k in ("evidence_id","payload_hash","run_id","incident_id")} for x in observed),
                    key=lambda x:(x["run_id"],x["evidence_id"]))
    if (d["observed_evidence"]!=expected or sorted(a["evidence_ids"])!=sorted(x["evidence_id"] for x in expected)
            or len({x["evidence_id"] for x in expected})!=len(expected)):
        raise ValueError("changed historical evidence")
    if h["temporal_order"]!="DEPENDENCY_OBSERVED_FIRST" or h["candidate"]["dependency_resource"]!=scope["resource"]:
        result["reason"]="TARGET_NOT_SUPPORTED_BY_CANDIDATE"
        return {"plan":result,"plan_sha256":digest(result)}
    matching=[x for x in h["dependency_evidence"] if x["run_id"]==target["run_id"] and x["incident_id"]==target["incident_id"]]
    if not matching or any(refs.get(x["evidence_id"])!={"evidence_id":x["evidence_id"],"payload_hash":x["payload_hash"]} for x in matching):
        result["reason"]="TARGET_EVIDENCE_NOT_VERIFIED"
        return {"plan":result,"plan_sha256":digest(result)}
    result.update(state="PROPOSED",reason="AGREED_EVIDENCE_BOUND_LAB_CANDIDATE",
                  candidate_id=a["candidate_id"],lab_action=scope,observed_evidence=expected,max_attempts=1)
    return {"plan":result,"plan_sha256":digest(result)}
