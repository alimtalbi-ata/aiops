"""Bounded read-only historical LAB references, never observed Evidence."""
from contextlib import closing
from datetime import datetime,timezone
from autonomous_resolution_memory import load
from enterprise_context import digest
from enterprise_correlation import timestamp

SCOPES={
    "NODE-CI-ENT-LINUX-PAR":("CPU_SATURATION","STOP_LAB_CPU_LOAD","LAB_BOUNDED_PROCESS_PROXY","CPU process proxy; check current process activity and compare with its baseline"),
    "NODE-CI-ENT-STORAGE-PAR":("DISK_CAPACITY","REMOVE_LAB_FIXTURE_FILES","LAB_LOGICAL_QUOTA","storage logical quota; check current available quota against baseline"),
    "NODE-CI-ENT-DB-PAY":("DB_CONNECTION_SATURATION","RELEASE_LAB_CONNECTIONS","LAB_SIMULATED_POOL","database simulated pool; check current connection count and query availability"),
}
LIMIT=3

def references(clock,resource,history_run_ids,evidence):
    if resource not in SCOPES:return []
    if not evidence or not history_run_ids:raise ValueError("missing current context")
    cutoff=min(timestamp(e["occurred_at"]) for e in evidence).replace(tzinfo=timezone.utc)
    current=set(history_run_ids)
    kind,action,measurement,label=SCOPES[resource]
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
        prior={case["source_run_id"],case["comparison_run_id"],case["refresh_run_id"]}
        if len(prior)!=3:raise ValueError("ambiguous learned runs")
        if learned>=cutoff or prior&current:continue
        result.append({"citation_id":"REF-"+digest({"learned_case":ident,"sha256":sha,"resource":resource}),
            "run_id":case["source_run_id"],"reference_id":ident,"version":1,"sha256":sha,"resource":resource,
            "excerpt":"Prior measured synthetic LAB recovery for "+label+". Historical reference only; assess current Evidence independently. No causal proof or action permission.",
            "observed_evidence":False})
        if len(result)==LIMIT:break
    return result
