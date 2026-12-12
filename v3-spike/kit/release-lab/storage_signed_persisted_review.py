"""Receiver-only bridge to the existing signed Storage advisory ledger.

Caller owns the live disposable receiver, its private read callback and the
two already prepared, isolated model services. No historical archive is
accepted as an authority; live context is checked before every review read.
"""
from datetime import datetime,timezone
from pathlib import Path
import os
import re
from ai_runtime import AdvisoryRuntime
from ai_invocation_ledger import InvocationLedger
from enterprise_clock import EnterpriseClock
from model_attestation import SPECS,attest
from storage_history_export import export_one
from storage_p2_twin_context import prepare,need

SOURCE="d482ff8405a3acca208f6e854a6483528a4c061a"
PORTS=(18134,18135)

def bind_join(join,daemon):
    need(type(join) is dict and join.get("classification")=="V3_STORAGE_SIGNED_NATIVE_CONTEXT_JOIN_ONLY"
         and join.get("result")=="PASS" and join.get("source_sha")==SOURCE
         and type(daemon) is str and re.fullmatch(r"[a-f0-9-]{36}",daemon)
         and join.get("receiver_daemon")==daemon
         and join.get("simulator_fixture_only") is True
         and all(join.get(k) is False for k in ("physical_io_verified","production_authorized","action_authorized","model_inference_performed"))
         and join.get("root_cause")=="UNKNOWN" and join.get("replication_lag_seconds")==1800
         and join.get("rpo_seconds")==300 and join.get("replication_link_up") is True
         and join.get("target_within_rpo") is False
         and type(join.get("counts")) is dict
         and all(type(join["counts"].get(k)) is int and join["counts"][k]==v for k,v in
                 (("runs",1),("incidents",1),("evidence",1),("run_events",1),("gates",0),("execution_receipts",0))))
    return {k:join[k] for k in ("run_id","incident_id","evidence_ref","topology_sha256","potential_exposure")}

def run_review(state,join,load,daemon,confirm):
    state=Path(state)
    need(state.is_absolute() and state.resolve()==state and state.is_dir()
         and state.stat().st_uid==os.getuid() and state.stat().st_mode&0o077==0
         and callable(load) and callable(confirm))
    pin=bind_join(join,daemon)
    def checked():
        need(confirm() is True)
        data=load()
        p=prepare(*data,datetime.now(timezone.utc))
        need(all(p[k]==pin[k] for k in ("run_id","incident_id","evidence_ref","topology_sha256"))
             and p["exposure"]["potential_exposure"]==pin["potential_exposure"]
             and p["wire"]["candidates"][0]["sample_values"]==[1800]
             and p["wire"]["candidates"][0]["threshold"]==301
             and p["replication_link_up"] is True and p["target_within_rpo"] is False
             and p["action_authorized"] is p["production_authorized"] is False)
        return data
    # Exclusive receiver-local claim: no automatic replay even after failure.
    journal=state/"storage-review"
    journal.mkdir(mode=0o700,exist_ok=False)
    history=state/"storage-history"
    need(not history.exists() and not history.is_symlink())
    need(confirm() is True)
    identities=[attest(port,*spec) for port,spec in zip(PORTS,SPECS)]
    providers={role:{"endpoint":f"http://127.0.0.1:{port}/v1/chat/completions","model":spec[0]}
               for role,port,spec in zip(("analyst","critic"),PORTS,SPECS)}
    ledger=InvocationLedger(journal)
    runtime=AdvisoryRuntime(ledger.clock,providers,forbidden_ports=(18141,18142,18143))
    snapshot=runtime.execute_storage_persisted(checked)
    rid=pin["run_id"]
    need(snapshot["run_id"]==rid and snapshot["durable_review_persisted"] is True)
    review=snapshot["record"]["review"]
    need(review["operational_decision"]=="DENY" and review["root_cause"]=="UNKNOWN"
         and review["action_authorized"] is review["production_authorized"] is False)
    need(confirm() is True and [attest(port,*spec) for port,spec in zip(PORTS,SPECS)]==identities)
    reopened=InvocationLedger.storage_review_snapshot(EnterpriseClock.open_historical(journal),rid)
    need(reopened==snapshot)
    exported=export_one(journal,history,rid)
    need(exported["record_sha256"]==snapshot["record_sha256"] and exported["records_exported"]==1)
    need(InvocationLedger.storage_review_snapshot(EnterpriseClock.open_historical(history),rid)==snapshot)
    calls=review["invocations"]
    complete=(review["state"] in ("MODELED_ALERT_REVIEWED","DISPUTED") and len(calls)==2
              and [c["role"] for c in calls]==["ANALYST","CRITIC"]
              and [c["model"] for c in calls]==[s[0] for s in SPECS]
              and all(c["status"]=="VALIDATED" for c in calls))
    # Historical integrity and inference completeness are independent verdicts.
    fields=("role","model","status","prompt_version","latency_ms","request_count","retry_count","usage_source",
            "prompt_tokens","completion_tokens","total_tokens")
    return {"classification":"V3_STORAGE_SIGNED_PERSISTED_REVIEW_ONLY","source_sha":SOURCE,
            "receiver_daemon":daemon,"run_id":rid,"incident_id":pin["incident_id"],
            "evidence_ref":pin["evidence_ref"],"topology_sha256":pin["topology_sha256"],
            "record_sha256":snapshot["record_sha256"],"journal_result":"PASS","history_export_result":"PASS",
            "model_pair_result":"PASS" if complete else "INCOMPLETE",
            "review_state":review["state"],"reason":review["reason"],
            "invocations":[{k:c[k] for k in fields} for c in calls],
            "models":identities,"model_digests_unchanged":True,
            "historical_only":True,"live_freshness_attested":False,
            "physical_io_verified":False,"root_cause":"UNKNOWN","operational_decision":"DENY",
            "action_authorized":False,"production_authorized":False}
