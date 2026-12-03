"""Private reference-only Learn adapter for completed enterprise proxy recovery.

The original Verify flags are immutable. Only a separate, independently
reloaded Temporal outcome can support a historical resolution reference.
No training, recurrence authority, causal inference or vendor action.
"""
from copy import deepcopy
import re
from enterprise_clock import EnterpriseClock
from enterprise_proxy_admission_journal import EnterpriseProxyHistoryReader
from enterprise_proxy_verify_evidence import read_persisted_comparison
from ai_invocation_ledger import InvocationLedger
from lab_enterprise_component_proxies import count,digest,require
from autonomous_resolution_memory import _remember_reference,load,catalog_for_run

EVENTS=("workflow_execution_started","activity_task_scheduled","activity_task_started",
        "activity_task_completed","workflow_execution_completed")

def validate_temporal_reference(action,proof,rid):
    require(type(proof) is dict and set(proof)=={
        "classification","workflow_id","history_event_count","history_sha256","event_ids",
        "activity_attempt","receipt_sha256","activity_links","production_authorized","worker_identity_attested"}
        and proof["classification"]=="ENTERPRISE_PROXY_TEMPORAL_SERVER_HISTORY"
        and proof["workflow_id"]==rid and proof["receipt_sha256"]==digest(action)
        and type(proof["history_event_count"]) is int and 5<=proof["history_event_count"]<=100
        and type(proof["history_sha256"]) is str and re.fullmatch(r"[a-f0-9]{64}",proof["history_sha256"])
        and type(proof["activity_attempt"]) is int and proof["activity_attempt"]==1
        and proof["production_authorized"] is False and proof["worker_identity_attested"] is False,
        "unverified Temporal receipt")
    ids=proof["event_ids"]
    require(type(ids) is dict and set(ids)==set(EVENTS),"history event fields")
    order=[ids[k] for k in EVENTS]
    require(all(type(i) is int and 1<=i<=proof["history_event_count"] for i in order)
            and order==sorted(set(order)),"history event order")
    links=proof["activity_links"]
    require(type(links) is dict and links=={
        "scheduled_event_id":ids["activity_task_scheduled"],
        "completed_scheduled_event_id":ids["activity_task_scheduled"],
        "completed_started_event_id":ids["activity_task_started"],
        "maximum_attempts":1,"workflow_type":"EnterpriseProxyAutonomousRecoveryWorkflow",
        "activity_type":"v3_enterprise_proxy_autonomous_restore"}
        and all(type(links[k]) is int for k in ("scheduled_event_id","completed_scheduled_event_id",
            "completed_started_event_id","maximum_attempts")),"history link mismatch")


def validate_reference(history,admission_id,*,read_workflow):
    require(type(history) is EnterpriseProxyHistoryReader and callable(read_workflow),
            "owner-free deployment readers required")
    read=history._read_context
    rid=history._run_id
    def sources():
        comparison=read_persisted_comparison(history,admission_id,read)
        action=history.read_fixture_action(admission_id)
        verify=history.read_fixture_verify(admission_id)
        review=InvocationLedger.enterprise_preaction_snapshot(history._clock,read,rid,history._review_id)
        history._guard.verify_committed(review,read)
        admission=history.read(admission_id)
        return comparison,action,verify,review,admission
    initial=sources()
    comparison,action,verify,review,admission=initial
    v=verify["record"]["verification"];b=action["binding"];a=review["assessment"]
    require(comparison["component_verdict"]==v["component_verdict"]=="RECOVERED"
            and comparison["original_run_id"]==b["run_id"]==v["run_id"]==rid
            and comparison["comparison_run_id"]!=rid
            and comparison["action_receipt_sha256"]==digest(action)
            and comparison["verify_record_sha256"]==verify["receipt_sha256"]
            and b["review_receipt_sha256"]==review["receipt_sha256"]
            and admission["consumed_at"]==action["consumed_at"]
            and a["state"]=="OBSERVATION_SUPPORTED" and a["root_cause"]=="UNKNOWN"
            and all(a[k] is False for k in ("causality_established","worker_action_verified","learn_eligible"))
            and all(comparison[k] is False for k in ("worker_action_verified","learn_eligible",
                "causality_established","production_authorized","action_authorized"))
            and len(a["invocations"])==2 and [i["role"] for i in a["invocations"]]==["ANALYST","CRITIC"]
            and all(i["status"]=="VALIDATED" and i["prompt_version"]=="E33_V2" for i in a["invocations"]),
            "no verified recovered reference")
    m=v["measurements"]
    require(count(m["baseline"],"SUCCESS")==5 and count(m["incident"],"UNAVAILABLE")==0
            and count(m["after"],"SUCCESS")==5,"not a measured recovery")
    actual,proof=deepcopy(read_workflow(rid))
    require(actual==action,"Temporal result differs from durable action")
    validate_temporal_reference(action,proof,rid)
    require(sources()==initial and deepcopy(read_workflow(rid))==(actual,proof),"Learn inputs changed")
    return {"classification":"SYNTHETIC_MEASURED_RESOLUTION_REFERENCE",
            "reference_profile":"ENTERPRISE_PROXY_HISTORICAL_ONLY_V1",
            "source_run_id":rid,"comparison_run_id":comparison["comparison_run_id"],
            "incident_id":v["incident_id"],"review_id":v["review_id"],
            "incident_type":v["incident_type"],"measurement_classification":v["measurement_classification"],
            "scope":b["lab_action"]["resource"],"action":b["lab_action"]["action"],
            "plan_sha256":b["plan_sha256"],"review_receipt_sha256":review["receipt_sha256"],
            "action_receipt_sha256":digest(action),"policy_readback_sha256":action["policy_readback_sha256"],
            "verification_sha256":verify["receipt_sha256"],"comparison_sha256":comparison["comparison_sha256"],
            "temporal_history_sha256":proof["history_sha256"],"temporal_proof_sha256":digest(proof),
            "outcome":"RECOVERED","measurements":m,
            "original_evidence":comparison["original_evidence"],"comparison_evidence":comparison["comparison_evidence"],
            "root_cause":"UNKNOWN","historical_only":True,"recurrence_advice_only":True,
            "worker_identity_attested":False,"causality_established":False,"observed_evidence":False,
            "action_authorized":False,"production_authorized":False,"operational_decision":"DENY"}


def remember_enterprise_proxy(clock,history,admission_id,*,read_workflow):
    require(type(clock) is EnterpriseClock and clock.path==history._clock.path
            and not getattr(clock,"_historical_read_only",False),"explicit existing memory writer required")
    content=validate_reference(history,admission_id,read_workflow=read_workflow)
    return _remember_reference(clock,content)


def verify_existing_enterprise_proxy_reference(history,admission_id,*,read_workflow):
    content=validate_reference(history,admission_id,read_workflow=read_workflow)
    record=load(history._clock,"LEARN-"+digest(content))
    require({k:v for k,v in record.items() if k not in ("case_id","learned_at")}==content,
            "learned reference changed")
    for rid in (content["source_run_id"],content["comparison_run_id"]):
        require(catalog_for_run(history._clock,rid)["cases"]==[{"case":record,"case_sha256":digest(record)}],
                "unexpected learned reference inventory")
    return record
