"""Pre-action diagnostic handoff over a server-owned, freshly loaded LAB context.

This module invokes the existing advisory engine, verifies the persisted review
and produces a bounded proposal. It never submits, approves or executes an action.
A caller must handle unavailable providers or escalation without auto-remediation.
"""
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
    return {"classification":"SYNTHETIC_LAB_PRE_ACTION_AI_REVIEW",
            "review_id":result["review_id"],"receipt_sha256":result["receipt_sha256"],
            "decision_sha256":handoff["decision_sha256"],"run_ids":stored["record"]["run_ids"],
            "context_sha256":stored["record"]["context_sha256"],"correlation_sha256":stored["record"]["correlation_sha256"],
            "state":stored["record"]["state"],"invocations":stored["record"]["invocations"],
            "rag_reference_count":len(context["candidates"][0]["reference_context"]),
            "plan":plan["plan"],"plan_sha256":plan["plan_sha256"],
            "action_authorized":False,"production_authorized":False,"operational_decision":"DENY"}


def readback(ledger, proof):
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
    return {"review_id":proof["review_id"],"decision_sha256":proof["decision_sha256"],
            "plan_sha256":proof["plan_sha256"],"production_authorized":False}
