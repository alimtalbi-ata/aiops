"""Bounded read-only historical LAB references, never observed Evidence."""
from contextlib import closing
from datetime import datetime,timezone
import re
from model_attestation import SPECS
from autonomous_resolution_memory import load
from enterprise_context import digest
from enterprise_correlation import timestamp

SCOPES={
    "NODE-CI-ENT-LINUX-PAR":("CPU_SATURATION","STOP_LAB_CPU_LOAD","LAB_BOUNDED_PROCESS_PROXY","CPU process proxy; check current process activity and compare with its baseline"),
    "NODE-CI-ENT-STORAGE-PAR":("DISK_CAPACITY","REMOVE_LAB_FIXTURE_FILES","LAB_LOGICAL_QUOTA","storage logical quota; check current available quota against baseline"),
    "NODE-CI-ENT-DB-PAY":("DB_CONNECTION_SATURATION","RELEASE_LAB_CONNECTIONS","LAB_SIMULATED_POOL","database simulated pool; check current connection count and query availability"),
}
NOVASHOP="NODE-CI-ENT-NOVASHOP-S3"
NOVASHOP_SCOPE=("NOVASHOP_S3_DOWN","RESTORE_LAB_S3_SINGLE_REPLICA","NOVASHOP_PHYSICAL_LAB_MEASUREMENT",
               "NovaShop object storage; independently compare current S3 availability, media HTTP status, and object integrity")
LIMIT=3

def novashop_prior_runs(case):
    """Two persisted runs: BASELINE/FAULT/REFRESH share the source Run.
    No extra refresh Run is invented. Learn is historical only."""
    from evidence_retrieval import index_references
    expected=[{"model":name,"manifest_sha256":sha,"expected_digest":sha,
               "full_digest_preconfigured":True,"engine_version":"0.11.4"} for name,sha in SPECS]
    prior={case["source_run_id"],case["comparison_run_id"]}
    if (len(prior)!=2 or not all(isinstance(x,str) and re.fullmatch(r"RUN-[A-F0-9]{16}",x) for x in prior)
            or "refresh_run_id" in case or case.get("model_attestations")!=expected
            or not all(isinstance(case.get(k),str) and re.fullmatch(r"[a-f0-9]{64}",case[k]) for k in
                ("plan_sha256","review_receipt_sha256","action_receipt_sha256","policy_readback_sha256",
                 "verification_sha256","temporal_history_sha256"))):
        raise ValueError("unverified NovaShop learned source")
    old=index_references(case["original_evidence"])
    new=index_references(case["comparison_evidence"])
    if len(old)!=3 or len(new)!=1 or set(old)&set(new):
        raise ValueError("ambiguous NovaShop learned evidence")
    return prior

def current_novashop_ids(current,evidence):
    """Check identity on server-verified references, without inferring freshness from hashes."""
    from evidence_retrieval import validated_reference
    if not all(isinstance(r,str) and re.fullmatch(r"RUN-[A-F0-9]{16}",r) for r in current):
        raise ValueError("invalid current NovaShop run")
    ids=set()
    for item in evidence:
        ident=validated_reference(item)["evidence_id"]
        if item.get("run_id") not in current or ident in ids:
            raise ValueError("foreign or duplicate NovaShop evidence")
        ids.add(ident)
    return ids

def references(clock,resource,history_run_ids,evidence):
    if resource not in SCOPES and resource!=NOVASHOP:return []
    if not evidence or not history_run_ids:raise ValueError("missing current context")
    cutoff=min(timestamp(e["occurred_at"]) for e in evidence).replace(tzinfo=timezone.utc)
    current=set(history_run_ids)
    if resource==NOVASHOP:
        current_ids=current_novashop_ids(current,evidence)
    kind,action,measurement,label=NOVASHOP_SCOPE if resource==NOVASHOP else SCOPES[resource]
    with closing(clock.connect()) as db:
        exists=db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='measured_resolution_memory'").fetchone()
        if not exists:return []
        rows=db.execute("""SELECT case_id,payload_hash FROM measured_resolution_memory
            WHERE json_extract(payload,'$.scope')=? AND json_extract(payload,'$.incident_type')=?
            ORDER BY json_extract(payload,'$.learned_at') DESC,case_id LIMIT 10001""",(resource,kind)).fetchall()
    if len(rows)>10000:raise ValueError("learned reference search truncated")
    result=[]
    for ident,sha in rows:
        case=load(clock,ident)
        learned=datetime.fromisoformat(case["learned_at"])
        if (learned.tzinfo is None or learned.utcoffset()!=timezone.utc.utcoffset(learned)
            or digest(case)!=sha or case["scope"]!=resource or case["incident_type"]!=kind
            or case["action"]!=action or case["measurement_classification"]!=measurement
            or case["classification"]!="SYNTHETIC_MEASURED_RESOLUTION_REFERENCE"
            or case["outcome"]!="RECOVERED" or case["root_cause"]!="UNKNOWN"
            or any(case[k] is not False for k in ("observed_evidence","production_authorized","action_authorized","causality_established"))
            or case["operational_decision"]!="DENY"):
            raise ValueError("invalid historical learned reference")
        if resource==NOVASHOP:
            prior=novashop_prior_runs(case)
            if any(ref["evidence_id"] in current_ids for ref in
                   case["original_evidence"]+case["comparison_evidence"]):
                continue
        else:
            prior={case["source_run_id"],case["comparison_run_id"],case["refresh_run_id"]}
            if len(prior)!=3:raise ValueError("ambiguous learned runs")
        if learned>=cutoff or prior&current:continue
        result.append({"citation_id":"REF-"+digest({"learned_case":ident,"sha256":sha,"resource":resource}),
            "run_id":case["source_run_id"],"reference_id":ident,"version":1,"sha256":sha,"resource":resource,
            "excerpt":"Prior measured synthetic LAB recovery for "+label+". Historical reference only; assess current Evidence independently. No causal proof or action permission.",
            "observed_evidence":False})
        if len(result)==LIMIT:break
    return result
