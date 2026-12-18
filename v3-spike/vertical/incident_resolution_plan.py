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
    return _propose(ledger,review_id,history,target,DurableApprovalGate.action_scope)

def _propose(ledger,review_id,history,target,scope_validator):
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
    scope=scope_validator(target["lab_action"])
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
    # Recheck persisted votes even on legacy receipts that predate the RAG
    # disagreement guard. Preserve the original inputs and fail closed at planning.
    learned = d.get("learned_references")
    if learned and d["analyst"] and d["critic"]:
        from rag_model_advisory import learned_reference_dispute
        if learned_reference_dispute({"reference_context": learned}, d["analyst"], d["critic"]):
            result["reason"] = "LEARN_REFERENCE_DISPUTE"
            return {"plan":result,"plan_sha256":digest(result)}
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


def propose_capacity(ledger,review_id,history,read_context,observation,*,fresh_observation=None):
    """Derive a proposal from persisted Analyst/Critic, not fixture hashes.

    read_context and observation originate from trusted owner-side readers.
    No inference, admission or execution here. A stale/closed target cannot
    become eligible merely because an earlier model review was favorable.
    """
    import json
    from copy import deepcopy
    from worker.v3_autonomous_contract import CAPACITY_PROFILE,CAPACITY_SCOPES
    o=deepcopy(observation)
    kind=o["incident_type"]
    action,resource=CAPACITY_SCOPES[kind]
    scope={"action":action,"resource":resource,"target_id":o["target_id"]}
    rid=o["run_id"];iid=o["incident_id"]
    core,ctx=deepcopy(read_context(rid))
    run=core["run"]
    if (run["run_id"]!=rid or run["incident_id"]!=iid or run["mode"]!="DEMO"
        or run["status"]!="CREATED" or core["production_authorized"] is not False
        or ctx["run_id"]!=rid or ctx["root"]!=resource or ctx["policy"]!="DENY"
        or ctx["production_authorized"] is not False
        or ctx["classification"]!="SYNTHETIC_LAB_CONTEXT"
        or o["resource"]!=resource or not re.fullmatch(r"[a-f0-9]{32}",scope["target_id"])):
        raise ValueError("unverified capacity target")
    refs=index_references(ctx["evidence"])
    if len(refs)!=2 or index_references(ctx["verified_signals"])!=refs:
        raise ValueError("complete live evidence required")
    phases={}
    for item in ctx["verified_signals"]:
        sig=item["signal"];ent=sig["enterprise"]
        if sig["source"]!="event:lab-capacity-live-probe" or ent["asset_id"]!=resource:
            raise ValueError("archive or foreign observation cannot propose")
        data=json.loads(ent["message"])
        if (set(data)!={"p","t","m","at"} or data["p"] not in ("baseline","fault")
            or data["p"] in phases or data["t"]!=o["target_id"]
            or datetime.fromisoformat(data["at"]).strftime("%Y-%m-%dT%H:%M:%SZ")!=ent["occurred_at"]):
            raise ValueError("invalid live evidence")
        phases[data["p"]]=data
    if (set(phases)!={"baseline","fault"} or phases["fault"]["m"]!=o["probe"]
        or phases["fault"]["at"]!=o["measured_at"]):
        raise ValueError("current fault not bound to Evidence")
    target={"run_id":rid,"incident_id":iid,"mode":"DEMO","evidence":ctx["evidence"],"lab_action":scope}
    view=_propose(ledger,review_id,history,target,lambda s:scope if s==scope else None)
    plan=view["plan"]
    plan.update(classification="SYNTHETIC_LAB_CAPACITY_RESOLUTION_PROPOSAL",
                profile=CAPACITY_PROFILE,incident_type=kind,observation_sha256=digest(o))
    if plan["state"]=="PROPOSED":
        # The agreed candidate must cover every canonical reference in each
        # selected run; never append evidence the models did not cite.
        groups={}
        for ref in plan["observed_evidence"]:
            groups.setdefault(ref["run_id"],[]).append(ref)
        for selected,observed in groups.items():
            c,d=deepcopy(read_context(selected))
            expected=[{"run_id":selected,"incident_id":c["run"]["incident_id"],**r} for r in d["evidence"]]
            if (c["run"]["run_id"]!=selected or c["run"]["mode"]!="DEMO"
                or d["run_id"]!=selected or d["production_authorized"] is not False
                or sorted(expected,key=lambda x:x["evidence_id"])!=sorted(observed,key=lambda x:x["evidence_id"])):
                plan.update(state="ESCALATE",reason="INCOMPLETE_AGREED_EVIDENCE",lab_action=None,max_attempts=0)
                break
    age=(datetime.now(timezone.utc)-datetime.fromisoformat(o["measured_at"])).total_seconds()
    if not 0<=age<=(300 if fresh_observation is not None else 60):
        plan.update(state="ESCALATE",reason="STALE_LIVE_OBSERVATION",lab_action=None,max_attempts=0)
    if deepcopy(read_context(rid))!=(core,ctx):raise ValueError("live context changed")
    result={"classification":"SYNTHETIC_LAB_CAPACITY_POLICY_INPUT","review_id":review_id,
            "plan":plan,"plan_sha256":digest(plan),"observation":o,
            "decision":"POLICY_REVIEW_REQUIRED" if plan["state"]=="PROPOSED" else "ESCALATE",
            "action_authorized":False,"production_authorized":False,"operational_decision":"DENY"}
    if fresh_observation is not None and plan["state"]=="PROPOSED":
        from policy.lab_autonomy import check_capacity_refresh
        r=deepcopy(fresh_observation)
        plan["fresh_observation_sha256"]=digest(r)
        result["fresh_observation"]=r
        result["plan_sha256"]=digest(plan)
        try:
            check_capacity_refresh(result,datetime.now(timezone.utc))
            refresh_core,refresh_ctx=read_context(r["run_id"])
            if (refresh_core["run"]["run_id"]!=r["run_id"] or refresh_core["run"]["incident_id"]!=r["incident_id"]
                or refresh_core["run"]["mode"]!="DEMO" or refresh_core["run"]["status"]!="CREATED"
                or refresh_ctx["run_id"]!=r["run_id"] or refresh_ctx["root"]!=r["resource"]
                or refresh_ctx["production_authorized"] is not False
                or refresh_ctx["evidence"]!=[{"evidence_id":r["evidence_id"],"payload_hash":r["payload_hash"]}]
                or len(refresh_ctx["verified_signals"])!=1):
                raise ValueError("unverified fresh context")
            item=refresh_ctx["verified_signals"][0];sig=item["signal"];ent=sig["enterprise"]
            if (index_references([item])!=index_references(refresh_ctx["evidence"])
                or sig["source"]!="event:lab-capacity-live-refresh" or ent["asset_id"]!=r["resource"]
                or ent["occurred_at"]!=datetime.fromisoformat(r["measured_at"]).strftime("%Y-%m-%dT%H:%M:%SZ")
                or json.loads(ent["message"])!={"p":"refresh","t":r["target_id"],"m":r["probe"],
                                               "at":r["measured_at"],"r":rid}):
                raise ValueError("unverified refresh signal")
        except (ValueError,KeyError,TypeError):
            plan.update(state="ESCALATE",reason="INVALID_FRESH_OBSERVATION",lab_action=None,max_attempts=0)
            result.update(decision="ESCALATE",plan_sha256=digest(plan))
    return result
