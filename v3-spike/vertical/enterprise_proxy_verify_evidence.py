"""Publish historical enterprise proxy local Verify through the existing ingestion contract.

No execution, fresh authorization or Worker/Learn proof. The deployment owns
both publication and readers. A comparison Run is never the original Run.
"""
from copy import deepcopy
from datetime import datetime, timezone
from enterprise_proxy_archive import ROOTS, STATUS, canonical, utc
from lab_enterprise_component_proxies import digest, require
from enterprise_proxy_admission_journal import EnterpriseProxyAdmissionJournal,EnterpriseProxyHistoryReader
from contextlib import closing
import json
from ai_invocation_ledger import InvocationLedger
import re
from evidence_retrieval import index_references
from ingestion_demo import ingest

SOURCE="lab-enterprise-proxy-verify"

def comparison_rows(journal,admission_id):
    """Derive a deterministic batch only from the verified durable journal."""
    require(type(journal) in (EnterpriseProxyAdmissionJournal,EnterpriseProxyHistoryReader) and type(admission_id) is str
            and re.fullmatch(r"LAB-[a-f0-9]{32}",admission_id),"private historical journal required")
    readback=journal.read_fixture_verify(admission_id)
    record=readback["record"]
    v=record["verification"]
    h=readback["receipt_sha256"]
    root=ROOTS[v["incident_type"]]
    stamp=utc(v["measurements"]["after"]["observed_at"]).strftime("%Y-%m-%dT%H:%M:%SZ")
    messages=[
        {"h":h,"p":"binding","a":admission_id,"r":v["run_id"],"t":v["target_id"]},
        {"h":h,"p":"receipt","a":v["action_receipt_sha256"],"o":v["observation_sha256"]},
        {"h":h,"p":"after","v":v["component_verdict"],"s":[[STATUS.index(s["status"]),s["elapsed_ns"]] for s in v["measurements"]["after"]["samples"]]},
    ]
    rows=[]
    for msg in messages:
        message=canonical(msg)
        require(len(message)<=256,"Verify event bound exceeded")
        rows.append({"id":f"epverify-{h[:32]}-{msg['p']}","kind":"event","source":SOURCE,
                     "resource":root,"tenant":"synthetic-demo","synthetic":True,"severity":"warning",
                     "enterprise":{"asset_id":root,"occurred_at":stamp,"message":message}})
    return readback,rows

def bind_comparison(journal,admission_id,comparison_run_id,read_context):
    history,rows=comparison_rows(journal,admission_id)
    v=history["record"]["verification"]
    original_run_id=v["run_id"]
    require(type(comparison_run_id) is str and re.fullmatch(r"RUN-[A-F0-9]{16}",comparison_run_id)
            and comparison_run_id!=original_run_id and callable(read_context),"distinct comparison required")
    old_core,old_ctx=deepcopy(read_context(original_run_id))
    core,ctx=deepcopy(read_context(comparison_run_id))
    original=old_core["run"]
    run=core["run"]
    root=ROOTS[v["incident_type"]]
    for c,x,rid in ((old_core,old_ctx,original_run_id),(core,ctx,comparison_run_id)):
        require(c["production_authorized"] is False and c["run"]["mode"]=="DEMO"
                and c["run"]["run_id"]==rid and x["run_id"]==rid
                and x["classification"]=="SYNTHETIC_LAB_CONTEXT"
                and x["policy"]=="DENY" and x["production_authorized"] is False
                and x["root"]==root,"foreign comparison context")
    require(original["incident_id"]==v["incident_id"] and run["incident_id"]!=original["incident_id"],
            "foreign source or reused incident")
    expected=ingest(rows)["incidents"][0]
    require(run["incident_id"]=="INC-CI-INGEST-"+digest(expected)[:32],"comparison incident mismatch")
    old_refs=index_references(old_ctx["evidence"])
    new_refs=index_references(ctx["evidence"])
    require(len(old_refs)==4 and len(new_refs)==3 and len(old_ctx["verified_signals"])==4 and len(ctx["verified_signals"])==3 and not set(old_refs)&set(new_refs)
            and index_references(old_ctx["verified_signals"])==old_refs
            and index_references(ctx["verified_signals"])==new_refs,"invalid Evidence references")
    # Bind the original review to the immutable persisted guarded publication.
    source=InvocationLedger.enterprise_preaction_snapshot(journal._clock,read_context,original_run_id,v["review_id"])
    journal._guard.verify_committed(source,read_context)
    require(source["binding"]["observation_sha256"]==v["observation_sha256"]
            and source["binding"]["target_id"]==v["target_id"]
            and source["binding"]["owner_id"]==v["owner_id"]
            and source["binding"]["incident_id"]==v["incident_id"]
            and index_references([source["binding"]["metadata"],*source["binding"]["bindings"].values()])==old_refs,"original review mismatch")
    require(sorted((item["signal"] for item in ctx["verified_signals"]),key=lambda x:x["event_id"])==expected["evidence"],
            "comparison signals mismatch")
    require(deepcopy(read_context(original_run_id))==(old_core,old_ctx)
            and deepcopy(read_context(comparison_run_id))==(core,ctx)
            and journal.read_fixture_verify(admission_id)==history,"comparison changed during binding")
    result={"classification":"SYNTHETIC_ENTERPRISE_PROXY_HISTORICAL_VERIFY_EVIDENCE",
            "original_run_id":original_run_id,"comparison_run_id":comparison_run_id,
            "original_incident_id":original["incident_id"],"comparison_incident_id":run["incident_id"],
            "review_id":v["review_id"],"admission_id":admission_id,"target_id":v["target_id"],
            "incident_type":v["incident_type"],"historical_only":True,
            "original_evidence":[old_refs[k] for k in sorted(old_refs)],
            "comparison_evidence":[new_refs[k] for k in sorted(new_refs)],
            "verify_record_sha256":history["receipt_sha256"],"action_receipt_sha256":v["action_receipt_sha256"],
            "component_verdict":v["component_verdict"],"live_freshness_attested":False,
            "worker_action_verified":False,"learn_eligible":False,"causality_established":False,
            "production_authorized":False,"action_authorized":False,"operational_decision":"DENY"}
    return {**result,"comparison_sha256":digest(result)}

def publish_comparison(journal,admission_id,publish_records,read_context):
    """Use the existing idempotent Core/Evidence publisher supplied by deployment."""
    require(type(journal) is EnterpriseProxyAdmissionJournal and callable(publish_records),"deployment publisher required")
    history,rows=comparison_rows(journal,admission_id)
    v=history["record"]["verification"]
    source=InvocationLedger.enterprise_preaction_snapshot(journal._clock,read_context,v["run_id"],v["review_id"])
    journal._guard.verify_committed(source,read_context)
    require(source["binding"]["observation_sha256"]==v["observation_sha256"]
            and source["binding"]["target_id"]==v["target_id"],"source publication mismatch")
    rid=publish_records(deepcopy(rows))
    return bind_comparison(journal,admission_id,rid,read_context)


def read_persisted_comparison(journal,admission_id,read_context):
    """No mutation or inference. Rebind the stored comparison to both live read APIs."""
    require(type(journal) in (EnterpriseProxyAdmissionJournal,EnterpriseProxyHistoryReader),"historical reader required")
    with closing(journal._connect()) as db:
        db.execute("PRAGMA query_only=ON")
        require(db.execute("SELECT 1 FROM sqlite_master WHERE name='enterprise_proxy_comparisons' AND type='table'").fetchone() is not None,"no comparison")
        row=db.execute("SELECT comparison_run_id,payload,payload_hash FROM enterprise_proxy_comparisons WHERE admission_id=?",(admission_id,)).fetchone()
        attempt=db.execute("SELECT verify_sha256 FROM enterprise_proxy_comparison_attempts WHERE admission_id=?",(admission_id,)).fetchone()
    require(row is not None,"no comparison")
    stored=json.loads(row[1])
    require(digest(stored)==row[2] and stored["comparison_run_id"]==row[0],"comparison receipt corrupted")
    verified=bind_comparison(journal,admission_id,row[0],read_context)
    require(verified==stored and attempt==(verified["verify_record_sha256"],),"comparison receipt mismatch")
    return verified


def persist_comparison(journal,admission_id,publish_records,read_context):
    """Reserve a single publication attempt; retain partial failures for reconciliation.

    Cross-store atomicity is not claimed. A failed reservation never triggers an
    automatic second publication. Completed receipts are re-read idempotently.
    """
    require(type(journal) is EnterpriseProxyAdmissionJournal and callable(publish_records),"private deployment publisher required")
    history,_=comparison_rows(journal,admission_id)
    with closing(journal._connect()) as db,db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE IF NOT EXISTS enterprise_proxy_comparison_attempts (admission_id TEXT PRIMARY KEY,verify_sha256 TEXT NOT NULL)")
        db.execute("CREATE TABLE IF NOT EXISTS enterprise_proxy_comparisons (admission_id TEXT PRIMARY KEY,comparison_run_id TEXT UNIQUE NOT NULL,payload TEXT NOT NULL,payload_hash TEXT NOT NULL)")
        prior=db.execute("SELECT verify_sha256 FROM enterprise_proxy_comparison_attempts WHERE admission_id=?",(admission_id,)).fetchone()
        complete=db.execute("SELECT 1 FROM enterprise_proxy_comparisons WHERE admission_id=?",(admission_id,)).fetchone()
        if prior is not None:
            require(prior[0]==history["receipt_sha256"] and complete is not None,"comparison attempt requires reconciliation")
        else:
            require(complete is None,"orphan comparison")
            db.execute("INSERT INTO enterprise_proxy_comparison_attempts VALUES(?,?)",(admission_id,history["receipt_sha256"]))
    if prior is not None:
        return read_persisted_comparison(journal,admission_id,read_context)
    verified=publish_comparison(journal,admission_id,publish_records,read_context)
    with closing(journal._connect()) as db,db:
        db.execute("BEGIN IMMEDIATE")
        current=db.execute("SELECT payload_hash FROM enterprise_proxy_verify WHERE admission_id=?",(admission_id,)).fetchone()
        require(current==(history["receipt_sha256"],) and verified["verify_record_sha256"]==history["receipt_sha256"],"Verify changed before comparison commit")
        db.execute("INSERT INTO enterprise_proxy_comparisons VALUES(?,?,?,?)",(admission_id,verified["comparison_run_id"],canonical(verified),digest(verified)))
    return read_persisted_comparison(journal,admission_id,read_context)
