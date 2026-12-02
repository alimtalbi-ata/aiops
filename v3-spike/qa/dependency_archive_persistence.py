"""Real LAB publication/readback of measured dependency proxy archives.
Uses the existing GAMMA ingestion and Verify routes; not a Worker admission.
"""
import json
import os
import subprocess
import sys
import threading
from urllib.request import Request, build_opener, ProxyHandler
from datetime import datetime, timezone
from dependency_component_archive import ROOTS, PHASES, archive_rows, validate_receipt, digest
from lab_service_dependency_fixtures import campaign
from multidomain_capacity_persistence import port, NoRedirect
from enterprise_context import Graph, normalize
from lab_context import get, dynamic_context
from core_ingest import read_ingestion_evidence
from ingestion_demo import ingest
from evidence_retrieval import index_references
from enterprise_clock import EnterpriseClock
from http_demo import server

def require(condition, reason):
    if not condition:
        raise ValueError(reason)

def qualify(prior=None):
    require(os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted"
            and os.environ.get("V3_ROOT")=="/tmp/aiops-v3-ci", "disposable CI LAB required")
    sha=subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip()
    require(sha==os.environ.get("GITHUB_SHA"),"checkout mismatch")
    cp,tp,ep=port("core",810),port("twin",811),port("evidence",812)
    token=os.environ["V3_LAB_TOKEN"]
    graph=Graph(get(tp,"/api/twin/graph"))
    receipts=[campaign(kind,restore=restore) for kind in ROOTS for restore in (True,False)] if prior is None else prior["receipts"]
    stamp=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if prior is None else prior["archive_stamp"]
    require(len(receipts)==4 and len({r["target_id"] for r in receipts})==4,"invalid episodes")
    plan=[]
    for receipt,(kind,restore) in zip(receipts,((k,r) for k in ROOTS for r in (True,False))):
        require(receipt["incident_type"]==kind and receipt["controller_restorations"]==int(restore)
                and validate_receipt(receipt)==("RECOVERED" if restore else "NOT_RECOVERED"),"unexpected measured outcome")
        rows=archive_rows(receipt,stamp)
        for row in rows:
            graph.validate_signal(ROOTS[kind],normalize(row["enterprise"],"event"))
        plan.append((receipt,rows))
    runs=set(); evidence=set(); cases=[]
    with server(core_config=(cp,token,"RUN-CI-CONTEXT"),
                context_config=(tp,ep,"NODE-CI-ROOT","INC-CI-CONTEXT"),
                policy_port=port("policy",813),
                enterprise_clock=EnterpriseClock(os.environ["V3_ROOT"])) as gamma:
        thread=threading.Thread(target=gamma.serve_forever,daemon=True);thread.start()
        origin=f"http://127.0.0.1:{gamma.server_port}"
        opener=build_opener(ProxyHandler({}),NoRedirect())
        def call(path,rows=None):
            req=Request(origin+path,data=None if rows is None else json.dumps(rows).encode(),
                        headers={"Origin":origin,"Content-Type":"application/json"})
            with opener.open(req,timeout=30) as response:
                return json.load(response)
        try:
            for i,(receipt,rows) in enumerate(plan):
                kind=receipt["incident_type"]
                if prior is None:
                    result=call("/api/v1/ingest/create",rows)
                    run=result["core"]["run"];refs=result["stored_evidence"]
                    replay=call("/api/v1/ingest/create",list(reversed(rows))+[rows[0]])
                    require(replay["core"]["run"]==run and index_references(replay["stored_evidence"])==index_references(refs),"replay mismatch")
                else:
                    saved=prior["cases"][i]
                    run=dynamic_context(cp,token,saved["run_id"],tp,ep,ROOTS[kind],multiasset=True)[0]["run"]
                    refs=saved["evidence"]
                rid=run["run_id"]
                require(run["mode"]=="DEMO" and rid not in runs,"run identity")
                idx=index_references(refs)
                corr=ingest(rows)["incidents"][0]
                observed=read_ingestion_evidence(ep,run,corr,refs)
                require(len(idx)==3 and index_references(observed)==idx and not evidence.intersection(idx),"evidence mismatch")
                verified=call("/api/v1/component-verification?run_id="+rid)
                require(verified["run_id"]==rid and verified["incident_id"]==run["incident_id"]
                        and verified["incident_type"]==kind and verified["receipt_sha256"]==digest(receipt)
                        and verified["component_verdict"]==receipt["verdict"]
                        and verified["measurements"]=={p:receipt[p] for p in PHASES}
                        and index_references(verified["evidence"])==idx,"Verify readback mismatch")
                require(all(verified[k] is False for k in ("fresh_post_action_observation","worker_action_verified","learn_eligible","causality_established","action_authorized","production_authorized"))
                        and verified["operational_decision"]=="DENY","unexpected authority")
                runs.add(rid);evidence.update(idx)
                cases.append({"run_id":rid,"incident_id":run["incident_id"],"incident_type":kind,
                              "evidence":[idx[k] for k in sorted(idx)],"verify":verified})
        finally:
            gamma.shutdown();thread.join(5)
    require(len(runs)==4 and len(evidence)==12,"incomplete campaign")
    report={"classification":"V3_DEPENDENCY_PROXY_ARCHIVE_PERSISTENCE","source_sha":sha,"archive_stamp":stamp,
            "result":"PASS_ARCHIVE_ONLY","receipts":receipts,"cases":cases,"runs":4,"evidence":12,
            "worker_executions":0,"learn_eligible":False,"production_authorized":False}
    if prior is not None:require(report==prior,"restart readback changed")
    return report

if __name__=="__main__":
    require(len(sys.argv) in (2,3) and sys.argv[1] in ("publish","readback"),"invalid mode")
    require((sys.argv[1]=="publish" and len(sys.argv)==2) or (sys.argv[1]=="readback" and len(sys.argv)==3),"invalid argument count")
    prior=None
    if sys.argv[1]=="readback":
        with open(sys.argv[2]) as source:prior=json.load(source)
    print(json.dumps(qualify(prior),sort_keys=True))
