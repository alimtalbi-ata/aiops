"""Read-only E32 product service restart qualification; never reconstruct an owner."""
import asyncio
import json
import os
import sys
import sqlite3
from contextlib import closing
from policy.lab_admission_journal import AdmissionJournal
from ai_invocation_ledger import InvocationLedger
from authority_restore_guard_candidate import snapshot
from pathlib import Path
from temporalio.client import Client
from core_read import read_run
from lab_context import get,dynamic_context
from dependency_component_archive import digest,require
from dependency_product_worker_campaign import local_relays,history_digest

def existing_database(path):
    require(path.is_file() and not path.is_symlink() and path.resolve()==path,
            "missing or unsafe owner database")
    db=sqlite3.connect(path.as_uri()+"?mode=ro",uri=True)
    db.execute("PRAGMA query_only=ON")
    return db

def owner_readback(case,read_context):
    root=Path("/state/e32-lab")
    prior=case["historical_proof"]
    review=prior["review"]
    rid=case["comparison"]["original_run_id"]
    aid=case["admission_id"]
    directory=root/"e32-verify-service"/f'{1 if case["expected"]=="RECOVERED" else 2}-{case["incident_type"]}'
    with closing(existing_database(root/"enterprise-e2"/"world.sqlite3")) as db:
        row=db.execute("SELECT review_id,run_id,target_id,payload,payload_hash FROM ai_preaction_reviews WHERE review_id=?",(case["review_id"],)).fetchone()
        require(row is not None and InvocationLedger._preaction_row(row,read_context,rid)==review,
                "persisted owner review changed")
    with closing(existing_database(directory/"admission.db")) as db:
        state=AdmissionJournal._read(db,aid)
        require(state==prior["admission"] and state["consumed_at"] is not None,
                "persisted admission changed")
        for table,expected,sha in (
            ("dependency_fixture_actions",prior["action_receipt"],case["action_sha256"]),
            ("dependency_fixture_verify",case["verification"]["record"],case["verification"]["record_sha256"])):
            # Table names are fixed code constants, never derived from input.
            row=db.execute("SELECT payload,payload_hash FROM "+table+" WHERE admission_id=?",(aid,)).fetchone()
            require(row is not None and json.loads(row[0])==expected
                    and digest(expected)==row[1]==sha,"persisted owner receipt changed")
    with closing(existing_database(directory/"authority.db")) as authority, closing(existing_database(directory/"witness.db")) as witness:
        actual=snapshot(authority)
        require(actual==prior["publication"]["authority_sha256"]
                and witness.execute("SELECT state,digest,lease FROM guard WHERE id=1").fetchone()==("READY",actual,None),
                "persisted publication guard changed")
    return {"admission_id":aid,"review_id":case["review_id"],"authority_sha256":actual,
            "action_sha256":case["action_sha256"],"verify_sha256":case["verification"]["record_sha256"]}

async def readback(report):
    require(report["source_sha"]==os.environ["V3_CLIENT_SOURCE_SHA"]
            and report["production_authorized"] is False
            and report["result"]=="PASS_SOURCE_PRODUCT_WORKER_REAL_MODELS"
            and report["historical_readback"]["cases"]==len(report["cases"])==4,
            "unqualified source campaign")
    token=os.environ["V3_LAB_TOKEN"]
    client=await asyncio.wait_for(Client.connect("temporal:7233"),timeout=15)
    seen_runs=set()
    seen_evidence=set()
    histories=[]
    owners=[]
    def read_context(rid):
        core,ctx=dynamic_context(18110,token,rid,18111,18112,"NODE-CI-ROOT",
                                 include_signals=True,multiasset=True)
        enriched=read_run(18110,token,rid,include_ingestion_scenario=True)
        require({k:v for k,v in enriched["run"].items() if k!="scenario_id"}==core["run"],
                "foreign Core projection")
        return enriched,ctx
    for case in report["cases"]:
        historical=case["historical_proof"]
        require(digest(historical)==case["historical_proof_sha256"],"invalid archived dossier")
        for snap in historical["snapshots"]:
            rid=snap["run"]["run_id"]
            require(rid==case["comparison"][snap["phase"]+"_run_id"] and rid not in seen_runs,"foreign archived Run")
            seen_runs.add(rid)
            core,ctx=dynamic_context(18110,token,rid,18111,18112,"NODE-CI-ROOT",
                                     include_signals=True,multiasset=True)
            enriched=read_run(18110,token,rid,include_ingestion_scenario=True)
            require(enriched["run"]==snap["run"] and
                    {k:v for k,v in enriched["run"].items() if k!="scenario_id"}==core["run"],
                    "Core Run changed after restart")
            rows=get(18112,"/api/evidence?run_id="+rid+"&limit=20")["items"]
            actual=sorted(({k:x[k] for k in ("evidence_id","payload_hash","payload")}
                          for x in rows),key=lambda x:x["evidence_id"])
            require(len(actual)==3 and actual==snap["evidence"],"Evidence changed after restart")
            require({e["evidence_id"]:e["payload_hash"] for e in actual}
                    =={e["evidence_id"]:e["payload_hash"] for e in ctx["verified_signals"]},
                    "Twin/context readback mismatch")
            for row in actual:
                require(row["evidence_id"] not in seen_evidence
                        and row["payload_hash"]==digest(row["payload"]),"invalid Evidence readback")
                seen_evidence.add(row["evidence_id"])
        owners.append(owner_readback(case,read_context))
        rid=case["comparison"]["original_run_id"]
        handle=client.get_workflow_handle(rid)
        history=await asyncio.wait_for(handle.fetch_history(),timeout=15)
        prior=case["temporal_history"]
        require(prior["workflow_id"]==rid and len(history.events)==prior["history_event_count"]
                and history_digest(history)==prior["history_sha256"],"Temporal history changed")
        result=await asyncio.wait_for(handle.result(),timeout=15)
        require(result==historical["action_receipt"] and digest(result)==prior["receipt_sha256"],
                "Temporal result changed")
        histories.append({"workflow_id":rid,"history_sha256":prior["history_sha256"],
                          "history_event_count":prior["history_event_count"],
                          "receipt_sha256":digest(result)})
    require(len(seen_runs)==8 and len(seen_evidence)==24 and len(histories)==4,"incomplete restart readback")
    return {"classification":"E32_PRODUCT_SERVICES_RESTART_READBACK",
            "source_sha":report["source_sha"],"result":"PASS_PRODUCT_SERVICE_READBACK",
            "runs":len(seen_runs),"evidence":len(seen_evidence),"histories":histories,
            "new_inferences":0,"new_worker_submissions":0,"owner_journal_reopened":True,
            "owner_readback":owners,
            "production_authorized":False,"learn_eligible":False}

if __name__=="__main__":
    require(len(sys.argv)==2 and os.environ.get("E32_OWNER_INTERNAL_LAB") is None
            and os.environ.get("V3_DEPENDENCY_ACTIVITY_TOKEN") is None
            and os.environ.get("V3_DEPENDENCY_READBACK_TOKEN") is None,"read-only process required")
    report=json.loads(Path(sys.argv[1]).read_text())
    with local_relays(False):
        print(json.dumps(asyncio.run(readback(report)),sort_keys=True))
