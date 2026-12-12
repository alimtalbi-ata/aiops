"""Source-built product Worker/Temporal plus separate private owner on LAB network.

Historical modes are unchanged. The opt-in cache owner mode only hands off
one fixture to independent Policy/Worker callers; it does not qualify Verify,
Learn, service restart or L4.
"""
import json
import os
import re
import sqlite3
import subprocess
import sys
from contextlib import ExitStack,contextmanager,nullcontext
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
from dependency_cache_temporal_readback import history_digest,temporal_history_proof,verify_execution
from dependency_preaction import PreactionOwner
from e32_probe_windows import retained_probe_windows, project_measured_window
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

async def worker_action(rid,args,token):
    submitted=await asyncio.to_thread(read_json,"worker",815,"POST",
        "/api/v3/lab/dependency/autonomous-start/"+rid,token,args,5)
    require(type(submitted) is dict,"unverified submission")
    temporal_run_id=submitted.get("temporal_run_id")
    require(submitted=={"workflow_id":rid,"run_id":rid,"executor":"temporal",
        "classification":"V3_E32_DEPENDENCY_WORKER_SUBMITTED","production_authorized":False,
        "temporal_run_id":temporal_run_id}
        and type(temporal_run_id) is str and re.fullmatch(
            r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}",temporal_run_id),"unverified submission")
    client=await Client.connect("temporal:7233")
    handle=client.get_workflow_handle(rid,run_id=temporal_run_id)
    result=await asyncio.wait_for(handle.result(follow_runs=False),timeout=50)
    history=await asyncio.wait_for(handle.fetch_history(),timeout=10)
    verify_execution(history,rid,temporal_run_id)
    return result,{**temporal_history_proof(rid,result,history),"temporal_run_id":temporal_run_id}

def parse_recipe_args(argv):
    if len(argv)==4:
        require(argv[3] in ("--cache-readback-only","--cache-policy-owner-only","--cache-policy-owner-not-recovered"),"unsupported E32 profile")
        ports=tuple(map(int,argv[1:3]))
        require(ports==(18114,18115),"targeted cache profiles require the real pinned pair")
        mode={"--cache-readback-only":True,"--cache-policy-owner-only":"cache-policy-owner",
              "--cache-policy-owner-not-recovered":"cache-policy-owner-not-recovered"}[argv[3]]
        return Path(argv[0]),ports,mode
    require(len(argv) in (1,3),"report path and optional two model ports required")
    return Path(argv[0]),tuple(map(int,argv[1:])) if len(argv)==3 else None,False


def cache_readback_window(owner,receipt,review_id,rid,token,loader,*,source_sha,report):
    require(owner._kind=="CACHE_CONNECTION_FAILURE" and owner._target_id==receipt["observation"]["target_id"],
            "foreign read-only fixture")
    require(receipt["observation"]["resource"]==ROOTS["CACHE_CONNECTION_FAILURE"],
            "foreign read-only asset")
    first=loader(review_id)
    prepared=first["prepared"]
    require(prepared["run_id"]==rid and prepared["review_id"]==review_id
            and prepared["action_authorized"] is False and prepared["production_authorized"] is False,
            "foreign read-only plan")
    with dependency_owner_server(None,action_token=None,read_token=token,enabled=lambda:True,
            internal_lab=True,preflight_loader=loader,review_id=review_id):
        window=owner.review_timeout(receipt,45)
        handoff={"classification":"E32_CACHE_READBACK_READY_ONLY","source_sha":source_sha,
                 "review_id":review_id,"run_id":rid,"incident_id":prepared["incident_id"],
                 "resource":receipt["observation"]["resource"],"target_id":prepared["target_id"],
                 "plan_sha256":digest(prepared),"window_seconds":window,
                 "action_authorized":False,"production_authorized":False}
        report["readback_handoff"]=handoff
        print(json.dumps(handoff,sort_keys=True),flush=True)
        threading.Event().wait(window)
    require(owner._target.attempts==0 and report["worker_executions"]==report["temporal_executions"]==0,
            "read-only recipe observed an action")
    report.update(result="READBACK_WINDOW_CLOSED",scope="OWNER_READY_NOT_POLICY_VERDICT")
    return True


def qualify(report_path,model_ports=None,*,cache_readback_only=False,cache_policy_owner=False,
            cache_not_recovered=False):
    require(os.environ.get("E32_OWNER_INTERNAL_LAB")=="1" and model_ports in (None,(18114,18115)),"private LAB campaign only")
    sha=os.environ["V3_CLIENT_SOURCE_SHA"]
    require(len(sha)==40 and all(c in "0123456789abcdef" for c in sha),"invalid source identity")
    cp,tp,ep=18110,18111,18112
    token=os.environ["V3_LAB_TOKEN"]
    require(type(cache_readback_only) is bool and type(cache_policy_owner) is bool
            and type(cache_not_recovered) is bool
            and (not cache_not_recovered or cache_policy_owner)
            and not (cache_readback_only and cache_policy_owner),"invalid E32 cache profile")
    if cache_policy_owner:
        from dependency_cache_owner_bootstrap import cache_policy_owner_window, role_config
        require(model_ports==(18114,18115),"independent cache owner requires the real pinned pair")
        role_config()
    readback_token=os.environ.get("V3_DEPENDENCY_POLICY_READBACK_TOKEN","")
    if cache_readback_only:
        from policy.lab_autonomy import matches
        require(model_ports==(18114,18115) and os.environ.get("AIOPS_V3_E32_POLICY_READBACK")=="1"
                and matches(readback_token,r"[a-f0-9]{64}") and readback_token!=token
                and readback_token not in (os.environ.get("V3_DEPENDENCY_ACTIVITY_TOKEN"),
                    os.environ.get("V3_DEPENDENCY_READBACK_TOKEN")),
                "read-only E32 deployment configuration required")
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
    if cache_policy_owner:
        report.update(classification="V3_E32_INDEPENDENT_CACHE_OWNER_ONLY",
                      worker_executions=None,temporal_executions=None,
                      recipe_expected_verdict="NOT_RECOVERED" if cache_not_recovered else "RECOVERED")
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
        case_plan=(("CACHE_CONNECTION_FAILURE",True),) if (cache_readback_only or cache_policy_owner) else (
            (k,r) for k in ROOTS for r in (True,False))
        for kind,recover in case_plan:
            with DependencyFixture(kind) as target, (
                    retained_probe_windows(target) if cache_policy_owner else nullcontext()
            ) as probe_book:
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
                if cache_policy_owner:
                    def store_verify(status):
                        report["owner_verify"]=status
                        # Sidecar only; do not modify, replay or reattest Verify.
                        report["measurement_window_readback"]=project_measured_window(
                            probe_book,status,run_id=rid,incident_id=handoff["incident_id"],source_sha=sha)
                        save()
                    with cache_policy_owner_window(owner=owner,ledger=ledger,receipt=receipt,
                            review_id=review_id,run_id=rid,read_context=read_context,publication_guard=guard,
                            db_path=guard_root/f"{repetition}-{kind}"/"independent-cache-attempt.db",
                            source_sha=sha,on_verify=store_verify,capture_canonical=True,
                            simulate_non_recovery=cache_not_recovered) as handoff:
                        report["owner_handoff"]=handoff
                        save()
                        print(json.dumps(handoff,sort_keys=True),flush=True)
                        threading.Event().wait(handoff["window_seconds"])
                    if cache_not_recovered:
                        phase=report["owner_verify"]
                        require(phase["status"]=="MEASURED","negative recipe requires completed measured action")
                        measured=phase["verification"]["record"]["verification"]
                        require(measured["component_verdict"]=="NOT_RECOVERED"
                                and [measured["measurements"][k]["successes"] for k in ("baseline","incident","after")]==[5,0,0]
                                and target.attempts==1,"negative recipe did not produce expected physical result")
                    report.update(result="OWNER_WINDOW_CLOSED",scope="OWNER_AND_LOCAL_VERIFY_NOT_WORKFLOW",
                                  local_action_attempts=target.attempts)
                    save()
                    return True
                if cache_readback_only:
                    from dependency_policy_preflight import guarded_readback_bundle
                    def load(ident):
                        require(ident==review_id,"foreign readback review")
                        return guarded_readback_bundle(ledger,owner,receipt,ident,rid,read_context,
                            publication_guard=guard,enabled=True)
                    finished=cache_readback_window(owner,receipt,review_id,rid,readback_token,load,
                                                   source_sha=sha,report=report)
                    save()
                    return finished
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
    path,ports,mode=parse_recipe_args(sys.argv[1:])
    with local_relays(ports is not None):
        raise SystemExit(0 if qualify(path,ports,cache_readback_only=mode is True,
                                  cache_policy_owner=mode in ("cache-policy-owner","cache-policy-owner-not-recovered"),
                                  cache_not_recovered=mode=="cache-policy-owner-not-recovered") else 1)
