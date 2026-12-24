"""Fresh review publication and historical binding, never admission or action.

The trusted controller retains the full receipt and bundle. Four normalized
Evidence events bind their hashes and the exact three measured probes.
"""
from copy import deepcopy
import re
from enterprise_proxy_preaction import EnterprisePreactionOwner,MAX_AGE_NS,DENIED
from enterprise_proxy_archive import ROOTS,STATUS,canonical,utc
from lab_enterprise_component_proxies import KINDS,count,digest,require
from ai_invocation_ledger import validate_receipt
from dual_model_advisory import _validate
from evidence_retrieval import index_references
from ingestion_demo import ingest

SOURCE="lab-enterprise-proxy-preaction"
ALIASES=("O001","O002","O003")
FALSE_FIELDS=("persisted_evidence","causality_established","model_independence_attested",
              "worker_action_verified","learn_eligible","action_authorized","production_authorized")


def validate(receipt,bundle):
    require(type(receipt) is dict and set(receipt)=={"observation","observation_sha256"},"receipt fields")
    o=receipt["observation"]
    require(type(o) is dict and set(o)=={"classification","owner_id","target_id","incident_type",
            "resource","measurement_classification","baseline","incident","baseline_to_incident_ns",
            "persisted_evidence","vendor_connection",*DENIED},"observation fields")
    require(o["classification"]=="SYNTHETIC_ENTERPRISE_PROXY_PREACTION_ONLY"
            and all(type(o[k]) is str and re.fullmatch(r"[a-f0-9]{32}",o[k]) for k in ("owner_id","target_id"))
            and o["incident_type"] in KINDS and o["resource"]==ROOTS[o["incident_type"]]
            and o["measurement_classification"]==KINDS[o["incident_type"]]
            and type(o["baseline_to_incident_ns"]) is int and 0<o["baseline_to_incident_ns"]<=MAX_AGE_NS
            and o["persisted_evidence"] is False and o["vendor_connection"] is False
            and o["action_authorized"] is False and o["production_authorized"] is False
            and o["operational_decision"]=="DENY" and digest(o)==receipt["observation_sha256"],"observation identity")
    require(type(bundle) is dict and set(bundle)=={"review","fresh_probe"},"bundle fields")
    probes=(o["baseline"],o["incident"],bundle["fresh_probe"])
    stamps=[]
    for p,status in zip(probes,("SUCCESS","UNAVAILABLE","UNAVAILABLE")):
        require(type(p) is dict and set(p)=={"samples","observed_at"},"probe fields")
        stamps.append(utc(p["observed_at"]))
        count(p,status)
        require(all(s["elapsed_ns"]<=MAX_AGE_NS for s in p["samples"]),"probe duration")
    require(stamps==sorted(stamps) and (stamps[-1]-stamps[0]).total_seconds()<=120,"probe time")
    v=bundle["review"]
    require(type(v) is dict and set(v)=={"classification","owner_id","target_id","incident_type","resource",
            "observation_sha256","observation_aliases","state","analyst","critic","invocations","root_cause",
            "confidence","operational_decision","review_sha256",*FALSE_FIELDS},"review fields")
    require(v["classification"]=="SYNTHETIC_ENTERPRISE_PROXY_PREACTION_MODEL_REVIEW"
            and all(v[k]==o[k] for k in ("owner_id","target_id","incident_type","resource"))
            and v["observation_sha256"]==receipt["observation_sha256"]
            and v["observation_aliases"]==dict(zip(ALIASES,map(digest,probes)))
            and v["review_sha256"]==digest({k:x for k,x in v.items() if k!="review_sha256"})
            and all(v[k] is False for k in FALSE_FIELDS) and v["root_cause"]=="UNKNOWN"
            and v["confidence"] is None and v["operational_decision"]=="DENY","review identity")
    calls=v["invocations"]
    require(type(calls) is list and 1<=len(calls)<=2,"invocation count")
    for i,c in enumerate(calls):
        require(validate_receipt(c)==c and c["role"]==("ANALYST","CRITIC")[i]
                and c["prompt_version"] in ("E33_V2","E33_V4"),"invocation identity")
    require(len({c["prompt_version"] for c in calls})==1,"mixed prompt versions")
    require(len(calls)==1 or calls[0]["model"]!=calls[1]["model"],"model pair")
    for i,role in enumerate(("analyst","critic")):
        answer=v[role]
        if i>=len(calls) or calls[i]["status"]!="VALIDATED":
            require(answer is None and len(calls)<=i+1,"unvalidated output")
            continue
        require(type(answer) is dict and set(answer)=={"candidate_id","observation_aliases","verdict"},"answer fields")
        wire={"candidate_id":answer["candidate_id"],"evidence_ids":answer["observation_aliases"],"verdict":answer["verdict"]}
        require(_validate(wire,{"C001":{"evidence_ids":list(ALIASES)}},role.upper(),"C001" if i else None)==wire,"citations")
        if answer["verdict"]=="ABSTAIN":require(len(calls)==i+1,"call after abstention")
    if len(calls)==2:require(v["analyst"]["verdict"]=="SELECT_CANDIDATE","critic without selection")
    if len(calls)==1 and v["analyst"] is not None:require(v["analyst"]["verdict"]=="ABSTAIN","missing critic")
    expected={"AGREE_CANDIDATE":"OBSERVATION_SUPPORTED","CHALLENGE_CANDIDATE":"DISPUTED"}.get(v["critic"]["verdict"] if v["critic"] else None,"UNKNOWN")
    require(v["state"]==expected,"review state")
    return o,probes,v


def rows_for(receipt,bundle):
    o,probes,v=validate(receipt,bundle)
    h=digest({"observation":receipt,"bundle":bundle})
    rows=[]
    def add(phase,stamp,data):
        message=canonical(data)
        require(len(message)<=256,"event size")
        rows.append({"id":f"ep-pre-{h[:32]}-{phase}","kind":"event","source":SOURCE,
                     "resource":o["resource"],"tenant":"synthetic-demo","synthetic":True,"severity":"warning",
                     "enterprise":{"asset_id":o["resource"],"occurred_at":utc(stamp).strftime("%Y-%m-%dT%H:%M:%SZ"),"message":message}})
    add("meta",probes[0]["observed_at"],{"h":h,"o":receipt["observation_sha256"],"r":v["review_sha256"],"k":o["incident_type"]})
    for alias,p in zip(ALIASES,probes):
        add(alias,p["observed_at"],{"h":h,"p":alias,"a":p["observed_at"],
                                  "s":[[STATUS.index(s["status"]),s["elapsed_ns"]] for s in p["samples"]]})
    return rows


def bind_readback(read_context,run_id,receipt,bundle):
    """Reconstruct exact events against trusted full receipt; historical only."""
    require(type(run_id) is str and re.fullmatch(r"RUN-[A-F0-9]{16}",run_id),"canonical run")
    o,_,v=validate(receipt,bundle)
    core,ctx=deepcopy(read_context(run_id))
    run=core["run"]
    require(run["run_id"]==run_id and run["mode"]=="DEMO" and re.fullmatch(r"INC-CI-INGEST-[a-f0-9]{32}",run["incident_id"])
            and core["production_authorized"] is False and ctx["classification"]=="SYNTHETIC_LAB_CONTEXT"
            and ctx["run_id"]==run_id and ctx["root"]==o["resource"] and ctx["policy"]=="DENY"
            and ctx["production_authorized"] is False,"readback scope")
    refs=index_references(ctx["evidence"]);rows=ctx["verified_signals"]
    require(len(refs)==4 and len(rows)==4 and refs==index_references(rows),"exact four references")
    events=rows_for(receipt,bundle)
    canonical_events=ingest(events)["incidents"][0]["evidence"]
    require(sorted((r["signal"] for r in rows),key=lambda s:s["event_id"])==canonical_events,"canonical event mismatch")
    by_event={r["signal"]["event_id"]:refs[r["evidence_id"]] for r in rows}
    bindings={alias:by_event[row["id"]] for alias,row in zip(ALIASES,events[1:])}
    require(deepcopy(read_context(run_id))==(core,ctx),"context changed")
    result={"classification":"SYNTHETIC_ENTERPRISE_PROXY_PREACTION_BINDING","run_id":run_id,
            "incident_id":run["incident_id"],"target_id":o["target_id"],"owner_id":o["owner_id"],
            "observation_sha256":receipt["observation_sha256"],"review_sha256":v["review_sha256"],
            "metadata":by_event[events[0]["id"]],"bindings":bindings,"state":v["state"],
            "historical_only":True,"live_freshness_attested":False,"review_persisted":False,
            "worker_action_verified":False,"learn_eligible":False,"root_cause":"UNKNOWN",**DENIED}
    return {**result,"binding_sha256":digest(result)}


def publish(owner,receipt,bundle,core_port,token,evidence_port,read_context):
    """Trusted LAB controller only. Publication may outlive freshness; no admission."""
    from core_ingest import create_and_persist
    require(type(owner) is EnterprisePreactionOwner,"deployment owner required")
    rows=rows_for(receipt,bundle)
    owner.begin_publication(receipt,bundle)
    result=create_and_persist(rows,core_port,token,evidence_port)
    require(result["production_authorized"] is False and len(result["stored_evidence"])==4,"publication scope")
    run=result["core"]["run"]
    binding=bind_readback(read_context,run["run_id"],receipt,bundle)
    require(binding["incident_id"]==run["incident_id"] and
            index_references([binding["metadata"],*binding["bindings"].values()])==index_references(result["stored_evidence"]),
            "publication readback mismatch")
    return binding
