"""Historical NovaShop advisory review; no live action authority."""
from copy import deepcopy
import re
from novashop_lab import records, topology_impact
from dual_model_advisory import config, call, _validate, AdvisoryRejection
from ai_invocation_ledger import validate_receipt
from enterprise_context import digest
from evidence_retrieval import index_references
from ingestion_demo import ingest

def candidate(case):
    obs=case["observation"]
    records(obs)  # Existing strict numeric and scenario binding.
    if obs["scenario_id"] not in ("NOVASHOP_S3_DOWN","NOVASHOP_S3_MEDIA_MISSING","NOVASHOP_S3_LATENCY"):
        raise ValueError("not a NovaShop S3 observation")
    run=case["run"]
    if (not re.fullmatch(r"RUN-[A-F0-9]{16}",run["run_id"]) or run["mode"]!="DEMO"):
        raise ValueError("invalid historical Run")
    incident=ingest(records(obs))["incidents"][0]
    if run["incident_id"]!="INC-CI-INGEST-"+digest(incident)[:32] or len(incident["evidence"])!=1:
        raise ValueError("invalid historical incident binding")
    refs=index_references(case["evidence"])
    if len(refs)!=1 or case["impact"]!=topology_impact(obs["scenario_id"]) or case["policy"]!="DENY" or case["rca"]!="UNKNOWN":
        raise ValueError("unverified historical case")
    event=incident["evidence"][0]
    payload={"run_id":run["run_id"],"incident_id":run["incident_id"],"signal":event,
             "correlation_id":incident["id"],"resource":incident["resource"]}
    if next(iter(refs.values()))["payload_hash"]!=digest(payload):
        raise ValueError("invalid historical Evidence content hash")
    return {"candidate_id":"C001","evidence_ids":["E001"],"scenario_id":obs["scenario_id"],
            "sample":obs["value"],"comparison":obs["comparison"].upper(),"threshold":obs["threshold"],"unit":obs["unit"]},next(iter(refs))

PROMPT_VERSION="E33_V3"
NOVASHOP_PROMPT_VERSION=PROMPT_VERSION
NOVASHOP_RETAINED_PROMPTS=("E33_V1","E33_V2","E33_V3")
PROMPT_DOMAINS={"E33_V1":"NOVASHOP_ARCHIVE_V1","E33_V2":"NOVASHOP_ARCHIVE_V2","E33_V3":"NOVASHOP_ARCHIVE_V3"}

def wire_context(item,prompt):
    """Versioned projection: old receipts retain their original canonical hash.
    V3 isolates the strict numeric predicate from the incident name, metric unit,
    and any interpretation of missing media. It never supplies the answer.
    """
    if prompt not in PROMPT_DOMAINS:
        raise ValueError("foreign NovaShop prompt")
    if prompt in ("E33_V1","E33_V2"):
        return {"classification":"NOVASHOP_HISTORICAL_THRESHOLD_ONLY","candidates":[deepcopy(item)]}
    return {"classification":"HISTORICAL_NUMERIC_PREDICATE_ONLY","candidates":[{
        "candidate_id":item["candidate_id"],"evidence_ids":deepcopy(item["evidence_ids"]),
        "left":item["sample"],"operator":{"LT":"<","GT":">"}[item["comparison"]],"right":item["threshold"]}]}

def review(case,analyst,critic,*,timeout=120,prompt_version=None):
    prompt_version=PROMPT_VERSION if prompt_version is None else prompt_version
    if prompt_version not in PROMPT_DOMAINS: raise ValueError("foreign NovaShop prompt")
    a,c=config(analyst),config(critic)
    if a["model"]==c["model"] or a["endpoint"]==c["endpoint"] or type(timeout) is not int or not 1<=timeout<=120: raise ValueError("distinct model configurations required")
    item,reference=candidate(case)
    wire=wire_context(item,prompt_version)
    out={"classification":"NOVASHOP_ARCHIVED_MODEL_ADVISORY","run_id":case["run"]["run_id"],
         "incident_id":case["run"]["incident_id"],"scenario_id":item["scenario_id"],
         "evidence":case["evidence"],"context_sha256":digest(wire),"case_sha256":digest(case),
         "state":"UNKNOWN","analyst":None,"critic":None,"invocations":[],
         "root_cause":"UNKNOWN","causality_established":False,"confidence":None,
         "action_authorized":False,"production_authorized":False,"operational_decision":"DENY",
         "live_freshness_attested":False,"worker_action_verified":False,"learn_eligible":False}
    selected=None
    for role,provider in (("ANALYST",a),("CRITIC",c)):
        payload=deepcopy(wire)
        if role=="CRITIC": payload["analyst_selection"]=deepcopy(selected)
        answer,receipt=call(role,provider,payload,timeout,domain=PROMPT_DOMAINS[prompt_version])
        if receipt["status"]=="RECEIVED":
            try: valid=_validate(answer,{"C001":item},role,"C001" if role=="CRITIC" else None)
            except AdvisoryRejection as exc: receipt.update(status="REJECTED",rejection_code=str(exc))
            else: receipt["status"]="VALIDATED"
        out["invocations"].append(validate_receipt(receipt))
        if receipt["status"]!="VALIDATED": break
        selected=valid
        out[role.lower()]={**valid,"evidence_ids":[reference] if valid["evidence_ids"] else []}
        if valid["verdict"]=="ABSTAIN": break
    if out["critic"] is not None:
        verdict=out["critic"]["verdict"]
        if verdict=="AGREE_CANDIDATE": out["state"]="OBSERVATION_SUPPORTED"
        elif verdict=="CHALLENGE_CANDIDATE": out["state"]="DISPUTED"
    return {**out,"review_sha256":digest(out)}

def validate_assessment(case,out,providers):
    item,reference=candidate(case)
    if type(out) is not dict or type(out.get("invocations")) is not list or not out["invocations"] or type(out["invocations"][0]) is not dict:
        raise ValueError("invalid NovaShop call sequence")
    prompt=out["invocations"][0].get("prompt_version")
    if not isinstance(prompt,str) or prompt not in PROMPT_DOMAINS: raise ValueError("foreign NovaShop prompt")
    expected={"classification":"NOVASHOP_ARCHIVED_MODEL_ADVISORY","run_id":case["run"]["run_id"],
              "incident_id":case["run"]["incident_id"],"scenario_id":item["scenario_id"],
              "evidence":case["evidence"],"context_sha256":digest(wire_context(item,prompt)),
              "case_sha256":digest(case),"root_cause":"UNKNOWN","causality_established":False,"confidence":None,
              "action_authorized":False,"production_authorized":False,"operational_decision":"DENY",
              "live_freshness_attested":False,"worker_action_verified":False,"learn_eligible":False}
    if (type(out) is not dict or set(out)!=set(expected)|{"state","analyst","critic","invocations","review_sha256"}
        or any(type(out[k]) is not type(v) or out[k]!=v for k,v in expected.items())
        or digest({k:v for k,v in out.items() if k!="review_sha256"})!=out["review_sha256"]):
        raise ValueError("unbound NovaShop assessment")
    calls=out["invocations"]
    if type(calls) is not list or [r["role"] for r in calls] not in (["ANALYST"],["ANALYST","CRITIC"]):
        raise ValueError("invalid NovaShop call sequence")
    for i,role in enumerate(("analyst","critic")):
        answer=out[role]
        receipt=calls[i] if i<len(calls) else None
        if receipt is not None and (validate_receipt(receipt)!=receipt or receipt["prompt_version"]!=prompt
                                     or receipt["model"]!=providers[i]["model"]):
            raise ValueError("invalid NovaShop invocation")
        if receipt is None or receipt["status"]!="VALIDATED":
            if answer is not None: raise ValueError("unvalidated NovaShop answer")
        elif answer!={"candidate_id":None,"evidence_ids":[],"verdict":"ABSTAIN"}:
            if (type(answer) is not dict or set(answer)!={"candidate_id","evidence_ids","verdict"}
                or answer["candidate_id"]!="C001" or answer["evidence_ids"]!=[reference]
                or answer["verdict"] not in (("SELECT_CANDIDATE",) if i==0 else ("AGREE_CANDIDATE","CHALLENGE_CANDIDATE"))):
                raise ValueError("foreign NovaShop citation")
    if len(calls)==2 and (out["analyst"] is None or out["analyst"]["verdict"]!="SELECT_CANDIDATE"):
        raise ValueError("critic without selected analyst")
    if len(calls)==1 and out["analyst"] is not None and out["analyst"]["verdict"]=="SELECT_CANDIDATE":
        raise ValueError("missing critic invocation")
    expected_state={"AGREE_CANDIDATE":"OBSERVATION_SUPPORTED","CHALLENGE_CANDIDATE":"DISPUTED"}.get(
        out["critic"]["verdict"] if out["critic"] else None,"UNKNOWN")
    if out["state"]!=expected_state: raise ValueError("invalid NovaShop state")
    return out
