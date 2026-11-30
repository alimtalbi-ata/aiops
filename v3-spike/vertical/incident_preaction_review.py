"""Pre-action diagnostic handoff over a server-owned, freshly loaded LAB context.

This module invokes the existing advisory engine, verifies the persisted review
and produces a bounded proposal. It never submits, approves or executes an action.
A caller must handle unavailable providers or escalation without auto-remediation.
"""
import json
from contextlib import closing
from ai_invocation_ledger import InvocationLedger
from enterprise_context import digest
from incident_resolution_plan import propose
from rag_model_advisory import prepare


def review_before_action(ledger, load_history, load_target, analyst, critic):
    history=load_history()
    target=load_target()
    context=prepare(history,ledger.clock)
    if len(context["candidates"])!=1:
        raise ValueError("one verified LAB candidate required")
    result=ledger.execute_rag(history,analyst,critic,timeout_seconds=120)
    stored=ledger.read(result["review_id"])
    handoff=ledger.read_decision(result["review_id"])
    if (stored["receipt_sha256"]!=result["receipt_sha256"]
            or stored["record"]["context_sha256"]!=digest(context)
            or stored["record"]["invocations"]!=result["assessment"]["invocations"]
            or handoff["decision"]["receipt_sha256"]!=stored["receipt_sha256"]):
        raise ValueError("unverified pre-action review")
    fresh=load_history()
    fresh_target=load_target()
    if digest(fresh)!=digest(history) or fresh_target!=target:
        raise ValueError("context or target changed during model inference")
    plan=propose(ledger,result["review_id"],fresh,fresh_target)
    proof={"classification":"SYNTHETIC_LAB_PRE_ACTION_AI_REVIEW",
            "review_id":result["review_id"],"receipt_sha256":result["receipt_sha256"],
            "decision_sha256":handoff["decision_sha256"],"run_ids":stored["record"]["run_ids"],
            "context_sha256":stored["record"]["context_sha256"],"correlation_sha256":stored["record"]["correlation_sha256"],
            "state":stored["record"]["state"],"invocations":stored["record"]["invocations"],
            "rag_reference_count":len(context["candidates"][0]["reference_context"]),
            "plan":plan["plan"],"plan_sha256":plan["plan_sha256"],
            "action_authorized":False,"production_authorized":False,"operational_decision":"DENY"}
    _persist(ledger,proof)
    return proof


def _persist(ledger, proof):
    """Immutable handoff, separate from HITL and execution journals."""
    raw=json.dumps(proof,sort_keys=True,separators=(",",":"),allow_nan=False)
    if len(raw.encode())>262144:raise ValueError("pre-action proof exceeds bound")
    with closing(ledger.clock.connect()) as db,db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE IF NOT EXISTS ai_preaction_plans (review_id TEXT PRIMARY KEY, run_id TEXT NOT NULL, payload TEXT NOT NULL, payload_hash TEXT NOT NULL)")
        if db.execute("SELECT COUNT(*) FROM ai_preaction_plans").fetchone()[0]>=10000:
            raise ValueError("pre-action plan capacity exhausted")
        db.execute("INSERT INTO ai_preaction_plans VALUES(?,?,?,?)",(proof["review_id"],proof["plan"]["run_id"],raw,digest(proof)))


def load_plan(ledger, review_id):
    """Read the actual stored proof, not a caller-supplied plan."""
    with closing(ledger.clock.connect()) as db:
        exists=db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='ai_preaction_plans'").fetchone()
        if not exists:raise KeyError("pre-action plan unavailable")
        row=db.execute("SELECT run_id,payload,payload_hash FROM ai_preaction_plans WHERE review_id=?",(review_id,)).fetchone()
    if row is None:raise KeyError("pre-action plan unavailable")
    proof=json.loads(row[1])
    if (digest(proof)!=row[2] or proof.get("classification")!="SYNTHETIC_LAB_PRE_ACTION_AI_REVIEW"
            or proof.get("review_id")!=review_id or proof["plan"]["run_id"]!=row[0]):
        raise ValueError("corrupt pre-action plan")
    _check_receipts(ledger,proof)
    return proof


def revalidate_for_policy(ledger, review_id, load_history, load_target):
    """Read-only admission input; Policy remains the independent authority."""
    proof=load_plan(ledger,review_id)
    fresh=propose(ledger,review_id,load_history(),load_target())
    if fresh!={"plan":proof["plan"],"plan_sha256":proof["plan_sha256"]}:
        raise ValueError("pre-action plan no longer matches current context")
    return {"classification":"SYNTHETIC_LAB_POLICY_ADMISSION_INPUT",
            "review_id":review_id,"plan_sha256":proof["plan_sha256"],
            "plan":fresh["plan"],"decision":"POLICY_REVIEW_REQUIRED" if fresh["plan"]["state"]=="PROPOSED" else "ESCALATE",
            "action_authorized":False,"production_authorized":False,"operational_decision":"DENY"}


def readback(ledger, proof):
    actual=load_plan(ledger,proof["review_id"])
    if actual!=proof:raise ValueError("stored pre-action plan differs from report")
    return {"review_id":proof["review_id"],"decision_sha256":proof["decision_sha256"],
            "plan_sha256":proof["plan_sha256"],"production_authorized":False}


def _check_receipts(ledger, proof):
    stored=ledger.read(proof["review_id"])
    handoff=ledger.read_decision(proof["review_id"])
    plan=proof["plan"]
    if (stored["receipt_sha256"]!=proof["receipt_sha256"] or handoff["decision_sha256"]!=proof["decision_sha256"]
            or stored["record"]["run_ids"]!=proof["run_ids"] or stored["record"]["context_sha256"]!=proof["context_sha256"]
            or stored["record"]["correlation_sha256"]!=proof["correlation_sha256"]
            or stored["record"]["state"]!=proof["state"] or stored["record"]["invocations"]!=proof["invocations"]
            or digest(plan)!=proof["plan_sha256"] or plan["review_id"]!=proof["review_id"]
            or plan["decision_sha256"]!=proof["decision_sha256"] or plan["review_receipt_sha256"]!=proof["receipt_sha256"]
            or plan["action_authorized"] is not False or plan["production_authorized"] is not False
            or proof["action_authorized"] is not False or proof["production_authorized"] is not False
            or plan["operational_decision"]!="DENY" or proof["operational_decision"]!="DENY"):
        raise ValueError("pre-action proof changed")
    return None
