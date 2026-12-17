"""Source-built product Worker/Temporal plus separate private owner on LAB network.

Explicit fixture or pinned real model pair; no independent Policy,
causal recovery, Learn or L4. No service restart in this campaign.
"""
import json
import os
import sqlite3
import subprocess
import sys
from contextlib import ExitStack,contextmanager
import asyncio
import socket
import socketserver
import select
import threading
from temporalio.client import Client
from worker.v3_e17_activity import read_json
from dependency_owner_http import dependency_owner_server
from pathlib import Path
from unittest.mock import patch
from dependency_component_archive import ROOTS,digest,require
from dependency_preaction import PreactionOwner
from dependency_preaction_integrated import guard_databases,guard_proof
from dependency_guarded_publication import GuardedReviewPublisher
from dependency_admission_journal import DependencyAdmissionJournal
from dependency_verify_evidence import publish_comparison,bind_comparison
from lab_service_dependency_fixtures import DependencyFixture
from ai_invocation_ledger import InvocationLedger
from core_ingest import create_and_persist
from core_read import read_run
from lab_context import get,dynamic_context
from enterprise_context import Graph,normalize
from dependency_policy_preflight import prepare_admission_input
from model_attestation import SPECS,attest
from time import monotonic_ns
from test_dependency_preaction_review import A,C,fake

@contextmanager
def local_relays(real_models=False):
    # Fixed internal destinations only; no listening on container interface.
    with ExitStack() as stack:
        endpoints=(("core",18110,810),("twin",18111,811),("evidence",18112,812))
        if real_models:
            endpoints+=(("v3-e32-a",18114,11434),("v3-e32-c",18115,11434))
        # Model calls may be silent during CPU inference; owner and HTTP client
        # still enforce the original freshness and request deadlines.
        for host,local,remote in endpoints:
            def handler(destination,port,idle_timeout):
                class Relay(socketserver.BaseRequestHandler):
                    def handle(self):
                        with socket.create_connection((destination,port),timeout=5) as upstream:
                            self.request.settimeout(5)
                            upstream.settimeout(5)
                            while True:
                                readable,_,_=select.select([self.request,upstream],[],[],idle_timeout)
                                if not readable:return
                                for source in readable:
                                    raw=source.recv(65536)
                                    if not raw:return
                                    (upstream if source is self.request else self.request).sendall(raw)
                return Relay
            server=stack.enter_context(socketserver.ThreadingTCPServer(("127.0.0.1",local),handler(host,remote,55 if host in ("v3-e32-a","v3-e32-c") else 8)))
            server.daemon_threads=True
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            stack.callback(server.shutdown)
        yield

def history_digest(history):
    # Complete ordered event bytes, without exporting potentially sensitive arguments.
    events=history.events
    require(0<len(events)<=100,"unexpected history size")
    encoded=[event.SerializeToString(deterministic=True).hex() for event in events]
    require(sum(map(len,encoded))<=4_194_304,"history exceeds archive bound")
    return digest(encoded)

async def worker_action(rid,args,token):
    submitted=await asyncio.to_thread(read_json,"worker",815,"POST",
        "/api/v3/lab/dependency/autonomous-start/"+rid,token,args,5)
    require(submitted=={"workflow_id":rid,"run_id":rid,"executor":"temporal",
        "classification":"V3_E32_DEPENDENCY_WORKER_SUBMITTED","production_authorized":False},"unverified submission")
    client=await Client.connect("temporal:7233")
    handle=client.get_workflow_handle(rid)
    result=await asyncio.wait_for(handle.result(),timeout=50)
    history=await asyncio.wait_for(handle.fetch_history(),timeout=10)
    event_fields=("workflow_execution_started","activity_task_scheduled","activity_task_started",
                  "activity_task_completed","workflow_execution_completed")
    events={}
    for name in event_fields:
        found=[e for e in history.events if e.HasField(name+"_event_attributes")]
        require(len(found)==1,"unexpected Temporal history")
        events[name]=found[0]
    start,scheduled,started,completed,finished=(events[n] for n in event_fields)
    sa=scheduled.activity_task_scheduled_event_attributes
    aa=started.activity_task_started_event_attributes
    ca=completed.activity_task_completed_event_attributes
    require(start.workflow_execution_started_event_attributes.workflow_type.name=="DependencyAutonomousRecoveryWorkflow"
            and sa.activity_type.name=="v3_dependency_autonomous_restore"
            and sa.retry_policy.maximum_attempts==1 and aa.attempt==1
            and aa.scheduled_event_id==scheduled.event_id
            and ca.scheduled_event_id==scheduled.event_id and ca.started_event_id==started.event_id,
            "foreign Temporal activity")
    proof={"classification":"E32_TEMPORAL_SERVER_HISTORY","workflow_id":rid,
           "history_event_count":len(history.events),
           "history_sha256":history_digest(history),
           "event_ids":{k:e.event_id for k,e in events.items()},
           "activity_attempt":aa.attempt,"receipt_sha256":digest(result),
           "activity_links":{"scheduled_event_id":aa.scheduled_event_id,
               "completed_scheduled_event_id":ca.scheduled_event_id,
               "completed_started_event_id":ca.started_event_id,
               "maximum_attempts":sa.retry_policy.maximum_attempts,
               "workflow_type":start.workflow_execution_started_event_attributes.workflow_type.name,
               "activity_type":sa.activity_type.name},
           "production_authorized":False,"worker_identity_attested":False}
    return result,proof

def qualify(report_path,model_ports=None):
    require(os.environ.get("E32_OWNER_INTERNAL_LAB")=="1" and model_ports in (None,(18114,18115)),"private LAB campaign only")
    sha=os.environ["V3_CLIENT_SOURCE_SHA"]
    require(len(sha)==40 and all(c in "0123456789abcdef" for c in sha),"invalid source identity")
    cp,tp,ep=18110,18111,18112
    token=os.environ["V3_LAB_TOKEN"]
    root=Path("/state/e32-lab")
    root.mkdir(mode=0o700,exist_ok=False)
    guard_root=root/"e32-verify-service"
    guard_root.mkdir(mode=0o700,exist_ok=False)
    graph=Graph(get(tp,"/api/twin/graph"))
    ledger=InvocationLedger(str(root))
    report={"classification":"V3_E32_SOURCE_PRODUCT_WORKER_VERIFY",
            "source_sha":sha,"result":"INCOMPLETE","model_mode":"DETERMINISTIC_TEST_DOUBLE",
            "real_model_invocations":0,"worker_executions":0,"temporal_executions":0,
            "production_authorized":False,"learn_eligible":False,"l4_ready":False,
            "owner_process_restarted":False,"cases":[]}
    def save():
        report_path.write_text(json.dumps(report,sort_keys=True,indent=2)+"\n")
    save()
    providers=(A,C)
    if model_ports is not None:
        require(type(model_ports) is tuple and len(model_ports)==2
                and all(type(p) is int and 1024<=p<=65535 and p not in (7770,7777,7790) for p in model_ports)
                and len(set(model_ports+(cp,tp,ep)))==5,"invalid model endpoints")
        providers=tuple({"endpoint":f"http://127.0.0.1:{p}/v1/chat/completions","model":spec[0]}
                        for p,spec in zip(model_ports,SPECS))
        report["model_mode"]="PINNED_REAL_MODELS"
        report["model_attestations"]=[attest(p,*spec) for p,spec in zip(model_ports,SPECS)]
        save()
    def read_context(rid):
        core,ctx=dynamic_context(cp,token,rid,tp,ep,"NODE-CI-ROOT",include_signals=True,multiasset=True)
        enriched=read_run(cp,token,rid,include_ingestion_scenario=True)
        require({k:v for k,v in enriched["run"].items() if k!="scenario_id"}==core["run"]
                and {k:v for k,v in enriched.items() if k!="run"}=={k:v for k,v in core.items() if k!="run"},
                "Core projection changed during scenario read")
        return enriched,ctx
    def publish(rows):
        for row in rows:
            graph.validate_signal(row["resource"],normalize(row["enterprise"],"event"))
        return create_and_persist(rows,cp,token,ep)["core"]["run"]["run_id"]
    def historical_proof(j,case):
        # Read only; never refresh a live grant, run inference or submit a Worker.
        admission_id=case["admission_id"]
        comparison=case["comparison"]
        action=j.read_fixture_action(admission_id)
        verify=j.read_fixture_verify(admission_id)
        require(digest(action)==case["action_sha256"]==comparison["action_receipt_sha256"]
                and verify==case["verification"],"historical action or Verify changed")
        require(bind_comparison(j,admission_id,comparison["comparison_run_id"],read_context)==comparison,
                "historical comparison changed")
        review=ledger.read_preaction(case["review_id"],read_context,comparison["original_run_id"])
        require(review["review_id"]==case["review_id"] and review["action_authorized"] is False
                and review["production_authorized"] is False,"invalid historical review")
        snapshots=[]
        for phase in ("original","comparison"):
            rid=comparison[phase+"_run_id"]
            core,ctx=read_context(rid)
            rows=get(ep,"/api/evidence?run_id="+rid+"&limit=20")["items"]
            expected={r["evidence_id"]:r["payload_hash"] for r in ctx["verified_signals"]}
            require(len(rows)==len(expected)==3,"historical Evidence inventory changed")
            entries=[]
            for row in rows:
                payload=row["payload"]
                require(row["evidence_id"] in expected
                        and row["payload_hash"]==expected[row["evidence_id"]]==digest(payload)
                        and payload["run_id"]==rid
                        and payload["incident_id"]==core["run"]["incident_id"]
                        and payload["resource"]==ctx["root"],"historical Evidence payload mismatch")
                entries.append({k:row[k] for k in ("evidence_id","payload_hash","payload")})
            require(len({x["evidence_id"] for x in entries})==3,"duplicate historical Evidence")
            snapshots.append({"phase":phase,"run":core["run"],
                              "evidence":sorted(entries,key=lambda x:x["evidence_id"])})
        publication=guard_proof(j._guard.authority,j._guard.witness,j._guard.scope,j._guard.token,review,read_context)
        return {"classification":"SYNTHETIC_E32_HISTORICAL_PROOF_ONLY",
                "admission":j.read(admission_id),"publication":publication,
                "action_receipt":action,"review":review,"snapshots":snapshots,
                "action_authorized":False,"production_authorized":False,"learn_eligible":False}
    pending=[]
    with ExitStack() as stack:
        for kind,recover in ((k,r) for k in ROOTS for r in (True,False)):
            with DependencyFixture(kind) as target:
                repetition=1 if recover else 2
                authority,witness,scope,key=stack.enter_context(
                    guard_databases(guard_root,sha,repetition,kind,target.target_id,token,create=True,exclusive_http_thread=True))
                guard=GuardedReviewPublisher(authority,witness,scope,key,0,graph)
                owner=PreactionOwner(target)
                target.inject()
                receipt=owner.observe()
                review_started=monotonic_ns()
                if model_ports is None:
                    with patch("dependency_preaction_review.call",side_effect=fake) as calls:
                        record=ledger.execute_preaction(owner,receipt,publish,read_context,*providers,publication_guard=guard)
                        require(calls.call_count==2,"expected fixture model pair")
                else:
                    record=ledger.execute_preaction(owner,receipt,publish,read_context,*providers,publication_guard=guard)
                    invocations=record["assessment"]["invocations"]
                    report["real_model_invocations"]+=len(invocations)
                    report.setdefault("review_attempts",[]).append({"incident_type":kind,"repetition":repetition,
                        "review_id":record["review_id"],"state":record["assessment"]["state"],"invocations":invocations})
                    save()
                    require(len(invocations)==2 and all(c["status"]=="VALIDATED" and c["model"]==SPECS[i][0]
                            for i,c in enumerate(invocations)),"unvalidated model pair; no intervention")
                    require(record["assessment"]["state"]=="OBSERVATION_SUPPORTED","advisory abstention; no intervention")
                review_elapsed_ns=monotonic_ns()-review_started
                rid=record["binding"]["run_id"]
                review_id=record["review_id"]
                prepared=prepare_admission_input(ledger,owner,receipt,review_id,rid,read_context,
                            publication_guard=guard,enabled=True)
                def connect(p=guard_root/f"{repetition}-{kind}"/"admission.db"):
                    return sqlite3.connect(p)
                j=DependencyAdmissionJournal(connect,ledger=ledger,owner=owner,receipt=receipt,
                    review_id=review_id,run_id=rid,read_context=read_context,publication_guard=guard,enabled=lambda:True)
                grant=j.issue(review_id)
                args={**grant,"review_id":review_id,"plan_sha256":digest(prepared)}
                action_started=monotonic_ns()
                with dependency_owner_server(j,action_token=os.environ["V3_DEPENDENCY_ACTIVITY_TOKEN"],
                        read_token=os.environ["V3_DEPENDENCY_READBACK_TOKEN"],enabled=lambda:True,internal_lab=True):
                    action,history=asyncio.run(worker_action(rid,args,token))
                require(j.read_fixture_action(grant["admission_id"])==action,"Worker receipt mismatch")
                report["worker_executions"]+=1
                report["temporal_executions"]+=1
                action_elapsed_ns=monotonic_ns()-action_started
                if not recover:
                    if target.server is not None:
                        with target.server.state_lock:target.server.failed=True
                    else:target.consumer_paused.set()
                verify_started=monotonic_ns()
                stored=j.verify_and_record_fixture(args,prepared=prepared)
                verify_elapsed_ns=monotonic_ns()-verify_started
                comparison=publish_comparison(j,grant["admission_id"],publish,read_context)
                expected="RECOVERED" if recover else "NOT_RECOVERED"
                require(comparison["component_verdict"]==expected
                        and comparison["original_run_id"]==rid
                        and comparison["verify_record_sha256"]==stored["record_sha256"]
                        and comparison["action_receipt_sha256"]==digest(action)
                        and target.attempts==1,"unexpected physical result or identity")
                require(all(comparison[k] is False for k in ("worker_action_verified","learn_eligible","production_authorized","action_authorized","live_freshness_attested")),"unexpected authority")
                # Existing idempotency contract must preserve the same comparison.
                require(publish_comparison(j,grant["admission_id"],publish,read_context)==comparison,
                        "comparison publication replay changed")
                case={"incident_type":kind,"expected":expected,"target_id":target.target_id,
                      "admission_id":grant["admission_id"],"review_id":review_id,
                      "action_sha256":digest(action),"local_action_attempts":target.attempts,
                      "verification":stored,"comparison":comparison,"temporal_history":history,
                      "durations_ns":{"review_and_publication":review_elapsed_ns,
                                      "local_action_with_admission":action_elapsed_ns,
                                      "verify_and_journal":verify_elapsed_ns}}
                historical=historical_proof(j,case)
                case["historical_proof"]=historical
                case["historical_proof_sha256"]=digest(historical)
                report["cases"].append(case)
                pending.append((j,case))
                save()
        # All fixture contexts have exited, while durable journal/guard readers
        # and product services remain available. This is not a service restart.
        for j,case in pending:
            repeated=historical_proof(j,case)
            require(repeated==case["historical_proof"]
                    and digest(repeated)==case["historical_proof_sha256"],
                    "historical proof changed after target teardown")
        report["historical_readback"]={"classification":"TARGET_TEARDOWN_READBACK_ONLY",
                                      "cases":len(pending),"new_inferences":0,
                                      "new_worker_submissions":0,"service_restart_qualified":False}
        runs={rid for _,c in pending for rid in (c["comparison"]["original_run_id"],c["comparison"]["comparison_run_id"])}
        evidence={r["evidence_id"] for _,c in pending for k in ("original_evidence","comparison_evidence") for r in c["comparison"][k]}
        require(len(runs)==8 and len(evidence)==24 and len({c["target_id"] for _,c in pending})==4,
                "cross-case identity collision")
        require(report["worker_executions"]==report["temporal_executions"]==4,"incomplete Worker campaign")
        if model_ports is not None:
            require(report["real_model_invocations"]==8,"incomplete real model pair inventory")
            require([attest(p,*spec) for p,spec in zip(model_ports,SPECS)]==report["model_attestations"],
                    "model identity changed during campaign")
        report.update(result=("PASS_SOURCE_PRODUCT_WORKER_REAL_MODELS" if model_ports is not None
                      else "PASS_SOURCE_PRODUCT_WORKER_FIXTURE_MODELS"),runs=len(runs),evidence=len(evidence),
                      recovered=sum(c["expected"]=="RECOVERED" for _,c in pending),
                      not_recovered=sum(c["expected"]=="NOT_RECOVERED" for _,c in pending),
                      service_restart_qualified=False,worker_identity_attested=False)
        save()
        print(json.dumps({k:v for k,v in report.items() if k not in ("cases","review_attempts","container_ids")},sort_keys=True))
        print(json.dumps({"case_metrics":[{"incident_type":c["incident_type"],"expected":c["expected"],
                     "durations_ns":c["durations_ns"]} for c in report["cases"]]},sort_keys=True))
    return True

if __name__=="__main__":
    require(len(sys.argv) in (2,4),"report path and optional two model ports required")
    ports=tuple(map(int,sys.argv[2:])) if len(sys.argv)==4 else None
    with local_relays(ports is not None):
        raise SystemExit(0 if qualify(Path(sys.argv[1]),ports) else 1)
