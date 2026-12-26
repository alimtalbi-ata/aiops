"""Real source LAB Worker, Temporal, models, guarded publication and measured Verify.

The owner remains private and in-process Policy journal is not a separate
Policy service. No real equipment, Learn, causal or OCI qualification.
"""
import asyncio
from contextlib import closing,contextmanager,ExitStack
from copy import deepcopy
import hashlib,hmac,json,os,select,socket,socketserver,sqlite3,sys,threading
from pathlib import Path
from time import monotonic_ns
from temporalio.client import Client
from worker.v3_e17_activity import read_json,LabHTTPResponseError
from enterprise_proxy_campaign_diagnostics import failure_details, invocation_statuses, invocation_rejection_codes
from ai_invocation_ledger import InvocationLedger
from collector_admission_fence import initialize,provision
from authority_restore_guard_candidate import provision_witness
from enterprise_context import Graph
from enterprise_proxy_archive import ROOTS
from enterprise_proxy_preaction import EnterprisePreactionOwner
from enterprise_proxy_guarded_publication import GuardedEnterpriseProxyPublisher
from enterprise_proxy_admission_journal import EnterpriseProxyAdmissionJournal,EnterpriseProxyHistoryReader
from enterprise_proxy_verify_evidence import persist_comparison,read_persisted_comparison
from enterprise_proxy_resolution_memory import remember_enterprise_proxy,verify_existing_enterprise_proxy_reference
from autonomous_resolution_memory import catalog_for_run
from core_ingest import create_and_persist
from enterprise_proxy_owner_http import enterprise_proxy_owner_server
from enterprise_proxy_policy_preflight import prepare
from lab_enterprise_component_proxies import EnterpriseProxy,KINDS,digest,require
from lab_context import get,dynamic_context
from core_read import read_run,read_catalog
from enterprise_two_episode_contract import HISTORICAL, select_cases
from enterprise_episode_report_contract import validate_report

@contextmanager
def local_relays(real_models=False):
    # Fixed internal destinations only; no listening on container interface.
    with ExitStack() as stack:
        endpoints=(("core",18110,810),("twin",18111,811),("evidence",18112,812))
        if real_models:
            endpoints+=(("v3-enterprise-a",18114,11434),("v3-enterprise-c",18115,11434))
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
            server=stack.enter_context(socketserver.ThreadingTCPServer(("127.0.0.1",local),handler(host,remote,55 if host in ("v3-enterprise-a","v3-enterprise-c") else 8)))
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

async def worker_action(rid,args,token,on_submitted):
    submitted=await asyncio.to_thread(read_json,"worker",815,"POST",
        "/api/v3/lab/enterprise-proxy/autonomous-start/"+rid,token,args,5)
    require(submitted=={"workflow_id":rid,"run_id":rid,"executor":"temporal",
        "classification":"V3_ENTERPRISE_PROXY_WORKER_SUBMITTED","production_authorized":False},"unverified submission")
    on_submitted()
    return await read_completed_workflow(rid)


async def read_completed_workflow(rid):
    """Read an existing completed workflow only. Never submit or signal."""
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
    require(start.workflow_execution_started_event_attributes.workflow_type.name=="EnterpriseProxyAutonomousRecoveryWorkflow"
            and sa.activity_type.name=="v3_enterprise_proxy_autonomous_restore"
            and sa.retry_policy.maximum_attempts==1 and aa.attempt==1
            and aa.scheduled_event_id==scheduled.event_id
            and ca.scheduled_event_id==scheduled.event_id and ca.started_event_id==started.event_id,
            "foreign Temporal activity")
    proof={"classification":"ENTERPRISE_PROXY_TEMPORAL_SERVER_HISTORY","workflow_id":rid,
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


def qualify(path):
    require(os.environ.get("ENTERPRISE_PROXY_OWNER_INTERNAL_LAB")=="1","private LAB only")
    sha=os.environ["V3_CLIENT_SOURCE_SHA"];token=os.environ["V3_LAB_TOKEN"]
    require(len(sha)==40 and all(c in "0123456789abcdef" for c in sha)
            and len(token)==64 and all(c in "0123456789abcdef" for c in token),"source identity")
    profile=os.environ.get("V3_ENTERPRISE_CAMPAIGN_PROFILE","historical-six")
    plan=select_cases(profile,HISTORICAL)
    expected_count=len(plan)
    expected_positive=sum(verdict=="RECOVERED" for _,verdict in plan)
    root=Path("/state/enterprise-proxy")
    require(not path.exists(),"fresh report required")
    root.mkdir(mode=0o700,exist_ok=False)
    report={"classification":"SOURCE_ENTERPRISE_PROXY_PRODUCT_WORKER_VERIFY",
            "source_sha":sha,"campaign_profile":profile,"result":"INCOMPLETE","cases":[],"production_authorized":False,
            "learn_eligible":False,"l4_ready":False,"independent_policy_service":False,
            "independent_restore_domain_attested":False,"service_restart_qualified":False,
            "owner_free_readback_qualified":False,"learn_reference_count":0,"learn_negative_reference_count":0}
    def save():
        tmp=path.with_suffix(".tmp")
        tmp.write_text(json.dumps(report,sort_keys=True,indent=2)+"\n")
        tmp.replace(path)
    save()
    cp,tp,ep=18110,18111,18112
    graph=Graph(get(tp,"/api/twin/graph"))
    ledger=InvocationLedger(root)
    providers=tuple({"endpoint":f"http://127.0.0.1:{port}/v1/chat/completions","model":model}
              for port,model in ((18114,"qwen2.5:0.5b-instruct"),(18115,"qwen2.5:7b-instruct")))
    def reader(kind):
        def read(rid):
            core,ctx=dynamic_context(cp,token,rid,tp,ep,ROOTS[kind],include_signals=True)
            enriched=read_run(cp,token,rid,include_ingestion_scenario=True)
            require({k:v for k,v in enriched["run"].items() if k!="scenario_id"}==core["run"]
                    and {k:v for k,v in enriched.items() if k!="run"}=={k:v for k,v in core.items() if k!="run"},"Core projection changed")
            return enriched,ctx
        return read
    def historical(j,case):
        aid=case["admission_id"];rid=case["run_id"]
        action=j.read_fixture_action(aid);verified=j.read_fixture_verify(aid)
        review=InvocationLedger.enterprise_preaction_snapshot(ledger.clock,j._read_context,rid,case["review_id"])
        committed=j._guard.verify_committed(review,j._read_context)
        comparison=read_persisted_comparison(j,aid,j._read_context)
        require(comparison==case["comparison"],"changed comparison")
        require(action==case["action"] and verified==case["verify"]
                and review["receipt_sha256"]==case["review"]["receipt_sha256"],"changed historical record")
        return {"action_sha256":digest(action),"verify_sha256":verified["receipt_sha256"],
                "review_sha256":review["receipt_sha256"],"publication":committed,"admission":j.read(aid),
                "comparison_sha256":comparison["comparison_sha256"]}
    pending=[]
    with ExitStack() as stack:
        # Keep the actual cases independent, and run the cheaper proxy types first
        # rather than consuming the UDP lease during initial model loading.
        for kind,verdict in plan:
            recover=verdict=="RECOVERED"
            case={"incident_type":kind,"expected":"RECOVERED" if recover else "NOT_RECOVERED","phase":"INITIAL","result":"INCOMPLETE"}
            report["cases"].append(case);save()
            try:
                with EnterpriseProxy(kind) as target:
                    directory=root/target.target_id;directory.mkdir(mode=0o700)
                    authority=stack.enter_context(closing(sqlite3.connect(directory/"authority.db",check_same_thread=False)))
                    witness=stack.enter_context(closing(sqlite3.connect(directory/"witness.db",check_same_thread=False)))
                    scope=("synthetic-demo",ROOTS[kind],"COLLECTOR-enterprise-proxy")
                    key=hmac.new(bytes.fromhex(token),f"enterprise-proxy:{sha}:{target.target_id}".encode(),hashlib.sha256).hexdigest()
                    initialize(authority);provision(authority,scope,key);provision_witness(authority,witness)
                    guard=GuardedEnterpriseProxyPublisher(authority,witness,scope,key,0,graph)
                    def connect(p=directory/"admission.db"):return sqlite3.connect(p)
                    read=reader(kind)
                    owner=EnterprisePreactionOwner(target);target.inject();obs=owner.observe()
                    deadline=owner.admission_deadline(obs)
                    case.update(target_id=target.target_id,observation=obs,phase="REVIEW");save()
                    review=ledger.execute_enterprise_preaction(owner,obs,cp,token,ep,read,*providers,publication_guard=guard)
                    rid=review["binding"]["run_id"];review_id=review["review_id"]
                    case.update(review=review,run_id=rid,review_id=review_id,
                                remaining_after_ledger_ns=max(0,deadline-monotonic_ns()),phase="ADMISSION");save()
                    case["phase"]="ADMISSION_MODEL_AGREEMENT";save()
                    inv=review["assessment"]["invocations"]
                    case["admission_diagnostics"]={
                        "observation_supported":review["assessment"]["state"]=="OBSERVATION_SUPPORTED",
                        "assessment_state":review["assessment"]["state"],
                        "critic_verdict":(review["assessment"].get("critic") or {}).get("verdict"),
                        "invocation_count":len(inv),
                        "invocation_statuses":invocation_statuses(inv),"invocation_rejection_codes":invocation_rejection_codes(inv),
                        "validated_count":sum(i["status"]=="VALIDATED" for i in inv),
                        "expected_model_order":len(inv)==2 and all(i["model"]==providers[n]["model"] for n,i in enumerate(inv)),
                        "lease_remaining":deadline>monotonic_ns()}
                    save()
                    require(review["assessment"]["state"]=="OBSERVATION_SUPPORTED" and len(inv)==2
                            and all(i["status"]=="VALIDATED" and i["model"]==providers[n]["model"] for n,i in enumerate(inv)),
                            "dual model not validated")
                    case["phase"]="ADMISSION_PREFLIGHT";save()
                    prepared=prepare(ledger,owner,obs,review_id,rid,read,publication_guard=guard,enabled=True)
                    case["phase"]="ADMISSION_JOURNAL";save()
                    j=EnterpriseProxyAdmissionJournal(connect,ledger=ledger,owner=owner,receipt=obs,
                        review_id=review_id,run_id=rid,read_context=read,publication_guard=guard,enabled=lambda:True)
                    case["phase"]="ADMISSION_ISSUE";save()
                    grant=j.issue(review_id);args={**grant,"review_id":review_id,"plan_sha256":digest(prepared)}
                    case.update(admission_id=grant["admission_id"],remaining_after_admission_ns=max(0,deadline-monotonic_ns()),
                                phase="WORKER_SUBMISSION");save()
                    def mark_submitted():
                        case["phase"]="TEMPORAL_READBACK";save()
                    with enterprise_proxy_owner_server(j,action_token=os.environ["V3_ENTERPRISE_PROXY_ACTIVITY_TOKEN"],
                            read_token=os.environ["V3_ENTERPRISE_PROXY_READBACK_TOKEN"],enabled=lambda:True,internal_lab=True):
                        action,proof=asyncio.run(worker_action(rid,args,token,mark_submitted))
                    require(j.read_fixture_action(grant["admission_id"])==action,"Worker receipt mismatch")
                    case.update(action=action,temporal_history=proof,phase="VERIFY");save()
                    if not recover:
                        # QA residual failure after the single completed action.
                        if kind=="NAS_PROTOCOL_UNAVAILABLE":target.path.rename(target.path.with_suffix(".offline"))
                        else:target.fault.set()
                    verify=j.verify_and_record_fixture(args)
                    case["verify"]=verify
                    require(verify["record"]["verification"]["component_verdict"]==case["expected"],"unexpected measured verdict")
                    case["phase"]="COMPARISON";save()
                    def publish_rows(rows):
                        result=create_and_persist(rows,cp,token,ep)
                        require(result["production_authorized"] is False and len(result["stored_evidence"])==3,"comparison publication scope")
                        return result["core"]["run"]["run_id"]
                    comparison=persist_comparison(j,grant["admission_id"],publish_rows,read)
                    def forbidden(rows):raise ValueError("completed comparison must not republish")
                    require(persist_comparison(j,grant["admission_id"],forbidden,read)==comparison,
                            "comparison changed on replay")
                    case["comparison"]=comparison
                    case["phase"]="HISTORICAL"
                    case["historical"]=historical(j,case)
                    case["result"]="PASS"
                    pending.append((directory,guard,case))
            except Exception as exc:
                # Do not retry any episode. Preserve phase and sanitized class.
                case.update(failure_details(exc,LabHTTPResponseError))
            save()
        for directory,guard,case in pending:
            def readonly(p=directory/"admission.db"):return sqlite3.connect(p.as_uri()+"?mode=ro",uri=True)
            j=EnterpriseProxyHistoryReader(readonly,clock=ledger.clock,review_id=case["review_id"],
                    run_id=case["run_id"],read_context=reader(case["incident_type"]),publication_guard=guard)
            require(historical(j,case)==case["historical"],"owner-free post-teardown historical mismatch")
            case["phase"]="LEARN";save()
            def temporal(rid):
                result,proof=asyncio.run(read_completed_workflow(rid))
                require(rid==case["run_id"] and result==case["action"] and proof==case["temporal_history"],"Temporal reference changed")
                return result,proof
            aid=case["admission_id"]
            if case["comparison"]["component_verdict"]=="RECOVERED":
                learned=remember_enterprise_proxy(ledger.clock,j,aid,read_workflow=temporal)
                require(verify_existing_enterprise_proxy_reference(j,aid,read_workflow=temporal)==learned,"Learn reference changed")
                case["learn"]={"state":"REFERENCES_ONLY","record":learned,"case_sha256":digest(learned)}
            else:
                for rid in (case["run_id"],case["comparison"]["comparison_run_id"]):
                    require(catalog_for_run(ledger.clock,rid)["cases"]==[],"negative outcome has resolution reference")
                case["learn"]={"state":"NO_LOCAL_REFERENCE"}
            case["phase"]="HISTORICAL";save()
        cases=report["cases"];completed=[c for c in cases if c["result"]=="PASS"]
        ids=[r["evidence_id"] for c in completed for r in c["comparison"]["original_evidence"]+c["comparison"]["comparison_evidence"]]
        runs={rid for c in completed for rid in (c["run_id"],c["comparison"]["comparison_run_id"])}
        require(len(ids)==len(set(ids))==7*len(completed) and len(runs)==2*len(completed),"cross-case identity")
        catalog=read_catalog(cp,token)
        require(runs<={i["run_id"] for i in catalog["items"]},"catalogue scope")
        report.update(completed=len(completed),runs=len(runs),evidence=len(ids),
                      owner_free_readback_qualified=len(pending)==expected_count,
                      learn_reference_count=sum(c.get("learn",{}).get("state")=="REFERENCES_ONLY" for c in completed),
                      learn_negative_reference_count=sum(c.get("learn",{}).get("state")=="NO_LOCAL_REFERENCE" for c in completed),
                      recovered=sum(c["expected"]=="RECOVERED" for c in completed),
                      not_recovered=sum(c["expected"]=="NOT_RECOVERED" for c in completed),
                      worker_receipts=sum("action" in c for c in cases),temporal_histories=sum("temporal_history" in c for c in cases),
                      validated_model_calls=sum(i["status"]=="VALIDATED" for c in cases if "review" in c for i in c["review"]["assessment"]["invocations"]),
                      historical_target_teardown_cases=len(pending),
                      result="PASS_SOURCE_ENTERPRISE_PROXY_WORKER_COMPARISON" if len(completed)==expected_count else "INCOMPLETE_SOURCE_ENTERPRISE_PROXY_WORKER_VERIFY")
        try:
            require(report["result"]=="PASS_SOURCE_ENTERPRISE_PROXY_WORKER_COMPARISON"
                    and report["learn_reference_count"]==expected_positive and report["learn_negative_reference_count"]==expected_count-expected_positive,"incomplete real integrated campaign")
            validate_report(report,profile,sha)
        except Exception:
            report["result"]="INCOMPLETE_SOURCE_ENTERPRISE_PROXY_WORKER_VERIFY"
            save()
            raise
        save()
    print(json.dumps({k:v for k,v in report.items() if k!="cases"},sort_keys=True))

if __name__=="__main__":
    require(len(sys.argv)==2,"report path required")
    with local_relays(True):
        qualify(Path(sys.argv[1]))
