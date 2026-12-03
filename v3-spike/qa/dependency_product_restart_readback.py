"""Read-only E32 product service restart qualification; never reconstruct an owner."""
import asyncio
import json
import os
import sys
from pathlib import Path
from temporalio.client import Client
from core_read import read_run
from lab_context import get,dynamic_context
from dependency_component_archive import digest,require
from dependency_product_worker_campaign import local_relays,history_digest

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
            "new_inferences":0,"new_worker_submissions":0,"owner_journal_reopened":False,
            "production_authorized":False,"learn_eligible":False}

if __name__=="__main__":
    require(len(sys.argv)==2 and os.environ.get("E32_OWNER_INTERNAL_LAB") is None
            and os.environ.get("V3_DEPENDENCY_ACTIVITY_TOKEN") is None
            and os.environ.get("V3_DEPENDENCY_READBACK_TOKEN") is None,"read-only process required")
    report=json.loads(Path(sys.argv[1]).read_text())
    with local_relays(False):
        print(json.dumps(asyncio.run(readback(report)),sort_keys=True))
