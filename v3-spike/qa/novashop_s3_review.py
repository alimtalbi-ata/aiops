"""Live S3 E34 review producer and private durable journal.
Trusted deployment callbacks only. No HTTP endpoint or action.
Evidence callbacks must independently read Core and Evidence; tests use fixtures.
"""
from contextlib import closing
from copy import deepcopy
import json
import time
from novashop_s3_admission import LiveS3Owner,validate_observation,require
from policy.lab_autonomy import digest,matches
from dual_model_advisory import config,call,_validate,AdvisoryRejection
from ai_invocation_ledger import validate_receipt

PROMPT="E34_V2"
RAG_PROMPT="E34_V4"
# Reserve time for independent reread, Policy, and a bounded effect dispatch.
# This is a conservative initial budget, not a measured SLA.
RESERVE_NS=8_000_000_000

def model_budget(owner):
    return max(0,(owner.deadline()-time.monotonic_ns()-RESERVE_NS)//1_000_000_000)
ROLES=("BASELINE","FAULT","REFRESH")
ALIASES=["O001","O002","O003"]

def prepare(owner,read_verified):
    require(type(owner) is LiveS3Owner and callable(read_verified))
    original=owner.original()
    fresh=owner.refresh()
    # The loader independently reads the original baseline and the exact two
    # fault observations from Evidence, not just identifiers supplied by a caller.
    snapshot=deepcopy(read_verified(original,fresh))
    require(type(snapshot) is dict and set(snapshot)=={"run","evidence","observations"})
    run=snapshot["run"];refs=snapshot["evidence"];obs=snapshot["observations"]
    require(run["mode"]=="DEMO" and run["scenario_id"]=="CI-INGEST" and run["status"]=="CREATED"
            and matches(run["run_id"],r"RUN-[A-F0-9]{16}") and matches(run["incident_id"],r"INC-CI-INGEST-[a-f0-9]{32}"))
    require(type(obs) is dict and set(obs)==set(ROLES) and obs["FAULT"]==original and obs["REFRESH"]==fresh)
    baseline=obs["BASELINE"]
    require(type(baseline) is dict and set(baseline)=={"target","s3"}
            and digest(baseline["target"])==original["baseline_sha256"]
            and baseline["target"]["replicas"]==1 and baseline["target"]["service_id"]==fresh["target"]["service_id"])
    from novashop_lab import SCENARIOS
    s=baseline["s3"]; family,resource,_,_,op,threshold,unit,_=SCENARIOS["NOVASHOP_S3_DOWN"]
    require(s["scenario_id"]=="NOVASHOP_S3_DOWN" and s["incident_type"]==family and s["resource"]=="novashop-"+resource
            and s["comparison"]==op and s["threshold"]==threshold and s["unit"]==unit
            and s["classification"]=="PROMETHEUS_LAB_OBSERVATION" and s["production_authorized"] is False
            and type(s["value"]) in (int,float) and s["value"]==1 and s["triggered"] is False
            and type(s["observed_at"]) is int and type(s["oldest_sample_at"]) in (int,float)
            and 0<=s["observed_at"]-s["oldest_sample_at"]<=20 and 0<=original["observed_at"]-s["observed_at"]<=60)
    require(type(refs) is list and len(refs)==3 and [e["observation_role"] for e in refs]==list(ROLES))
    require(len({e["evidence_id"] for e in refs})==3)
    for e in refs:
        require(set(e)=={"evidence_id","payload_hash","run_id","incident_id","observation_role"}
                and matches(e["evidence_id"],r"EVD-[A-F0-9]{16}")
                and e["run_id"]==run["run_id"] and e["incident_id"]==run["incident_id"]
                and e["payload_hash"]==digest({"run_id":run["run_id"],"incident_id":run["incident_id"],
                     "observation_role":e["observation_role"],"observation":obs[e["observation_role"]]}))
    owner.refresh()
    return snapshot

def review(owner,snapshot,analyst,critic,*,historical=None):
    a,c=config(analyst),config(critic)
    require(a["model"]!=c["model"] and a["endpoint"]!=c["endpoint"])
    obs=snapshot["observations"];refs=snapshot["evidence"];run=snapshot["run"]
    require(obs["FAULT"]==owner.original())
    target=owner.refresh()["target"]
    candidate={"candidate_id":"C001","evidence_ids":ALIASES,
               "s3_up":[obs[role]["s3"]["value"] for role in ROLES],
               "media_503":[sum(m["status"]==503 for m in obs[role]["media"]) for role in ROLES[1:]],
               "pg_up":[obs[role]["postgres"]["value"] for role in ROLES[1:]]}
    wire={"classification":"NOVASHOP_S3_LIVE_PREACTION_ONLY","candidates":[candidate]}
    prompt=PROMPT if historical is None else RAG_PROMPT
    domain="NOVASHOP_PREACTION_V2" if historical is None else "NOVASHOP_PREACTION_V4"
    if historical is not None:
        require(historical["classification"]=="NOVASHOP_LIVE_RAG_HISTORICAL_REFERENCE"
                and historical["current_run_id"]==run["run_id"] and historical["snapshot_sha256"]==digest(snapshot)
                and historical["current_evidence_ids"]==sorted(e["evidence_id"] for e in refs)
                and all(historical[k] is False for k in ("observed_evidence","action_authorized","production_authorized"))
                and historical["reference"]["observed_evidence"] is False)
        measured=historical["historical_measurements"]
        require(type(measured) is dict and set(measured)=={"outcome","s3_up_after"}
                and measured["outcome"]=="RECOVERED" and type(measured["s3_up_after"]) is int and measured["s3_up_after"]==1)
        # Compact numeric projection of the retained recovery, not an instruction.
        # Full reference, evidence exclusions and digests stay in the journal.
        wire["historical_reference"]={"alias":"H001","s3_up_after":measured["s3_up_after"],"observed_evidence":False}
    out={"classification":"NOVASHOP_S3_LIVE_PREACTION_REVIEW","review_id":"NSP-"+digest([run["run_id"],digest(refs),prompt])[:32],
         "run_id":run["run_id"],"incident_id":run["incident_id"],"target":target,
         "observation_sha256":obs["FAULT"]["observation_sha256"],"evidence_sha256":digest(refs),
         "state":"UNKNOWN","analyst":None,"critic":None,"invocations":[],"receipt_persisted":False,
         "action_authorized":False,"production_authorized":False,"operational_decision":"DENY"}
    if historical is not None:
        out["historical_context"]=deepcopy(historical)
        out["model_context_sha256"]={}
    selected=None
    for role,provider in (("ANALYST",a),("CRITIC",c)):
        owner.refresh()
        budget=model_budget(owner)
        if budget<1: break
        payload=deepcopy(wire)
        if role=="CRITIC":payload["analyst_selection"]=deepcopy(selected)
        if historical is not None:out["model_context_sha256"][role]=digest(payload)
        answer,inv=call(role,provider,payload,min(60,budget),domain=domain)
        require(inv["role"]==role and inv["model"]==provider["model"] and inv["prompt_version"]==prompt)
        if inv["status"]=="RECEIVED":
            try:valid=_validate(answer,{"C001":candidate},role,"C001" if role=="CRITIC" else None)
            except AdvisoryRejection as exc:inv.update(status="REJECTED",rejection_code=str(exc))
            else:inv["status"]="VALIDATED"
        out["invocations"].append(validate_receipt(inv))
        owner.refresh()
        if inv["status"]!="VALIDATED":break
        selected=valid
        out[role.lower()]={**valid,"evidence_ids":sorted(e["evidence_id"] for e in refs) if valid["evidence_ids"] else []}
        if valid["verdict"]=="ABSTAIN":break
    if out["critic"] is not None:
        out["state"]={"AGREE_CANDIDATE":"OBSERVATION_SUPPORTED","CHALLENGE_CANDIDATE":"DISPUTED"}.get(out["critic"]["verdict"],"UNKNOWN")
    owner.refresh()
    return {**out,"receipt_sha256":digest(out)}

class ReviewJournal:
    """Reserve before inference; never automatically retry an interrupted call."""
    def __init__(self,connect):
        require(callable(connect));self._connect=connect
        with closing(connect()) as db,db:
            db.execute("CREATE TABLE IF NOT EXISTS novashop_live_review (run_id TEXT PRIMARY KEY, review_id TEXT NOT NULL UNIQUE, snapshot_sha256 TEXT NOT NULL, payload TEXT, payload_hash TEXT)")
    def execute(self,owner,read_verified,analyst,critic,*,read_exact=None,historical_reader=None):
        snapshot=prepare(owner,read_verified)
        rid=snapshot["run"]["run_id"];sha=digest(snapshot)
        historical=None
        if historical_reader is not None:
            require(callable(read_exact) and callable(historical_reader))
            historical=historical_reader(snapshot,read_exact)
            require(historical is not None)
        prompt=PROMPT if historical is None else RAG_PROMPT
        review_id="NSP-"+digest([rid,digest(snapshot["evidence"]),prompt])[:32]
        with closing(self._connect()) as db,db:
            db.execute("BEGIN IMMEDIATE")
            require(db.execute("SELECT 1 FROM novashop_live_review WHERE run_id=?",(rid,)).fetchone() is None)
            db.execute("INSERT INTO novashop_live_review VALUES(?,?,?,NULL,NULL)",(rid,review_id,sha))
        receipt=review(owner,snapshot,analyst,critic,historical=historical)
        owner.refresh()
        require(receipt["review_id"]==review_id and receipt["receipt_persisted"] is False)
        # Only the journal can return a persisted receipt after commit/readback.
        receipt.pop("receipt_sha256");receipt["receipt_persisted"]=True
        receipt["receipt_sha256"]=digest(receipt)
        with closing(self._connect()) as db,db:
            db.execute("BEGIN IMMEDIATE")
            require(db.execute("UPDATE novashop_live_review SET payload=?,payload_hash=? WHERE run_id=? AND payload IS NULL",
                    (json.dumps(receipt,sort_keys=True,separators=(",",":")),digest(receipt),rid)).rowcount==1)
        return self.read(review_id,owner,read_exact if read_exact is not None else lambda:deepcopy(snapshot))
    def read(self,review_id,owner,read_exact):
        # read_exact must re-read the same persisted observations, not generate
        # a new Evidence ID on each call. The owner separately remeasures live.
        require(type(owner) is LiveS3Owner and callable(read_exact))
        snapshot=deepcopy(read_exact());owner.refresh()
        with closing(self._connect()) as db:
            row=db.execute("SELECT run_id,snapshot_sha256,payload,payload_hash FROM novashop_live_review WHERE review_id=?",(review_id,)).fetchone()
        require(row is not None and row[2] is not None and row[0]==snapshot["run"]["run_id"] and row[1]==digest(snapshot))
        receipt=json.loads(row[2])
        require(digest(receipt)==row[3] and receipt["review_id"]==review_id
                and receipt["receipt_sha256"]==digest({k:v for k,v in receipt.items() if k!="receipt_sha256"})
                and receipt["observation_sha256"]==owner.original()["observation_sha256"]
                and receipt["evidence_sha256"]==digest(snapshot["evidence"]))
        return {"run":snapshot["run"],"review":receipt,"evidence":snapshot["evidence"]}
