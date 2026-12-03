"""Read the completed enterprise LAB from existing stores only, in a new process."""
import asyncio
from contextlib import closing,ExitStack
import hashlib,json,os,re,sqlite3,sys
from pathlib import Path
from enterprise_clock import EnterpriseClock
from ai_invocation_ledger import InvocationLedger
from enterprise_context import Graph
from enterprise_proxy_archive import ROOTS
from enterprise_proxy_guarded_publication import GuardedEnterpriseProxyPublisher
from enterprise_proxy_admission_journal import EnterpriseProxyHistoryReader
from enterprise_proxy_verify_evidence import read_persisted_comparison
from enterprise_proxy_resolution_memory import verify_existing_enterprise_proxy_reference
from autonomous_resolution_memory import catalog_for_run
from authority_restore_guard_candidate import open_existing
from lab_enterprise_component_proxies import digest,require
from lab_context import get,dynamic_context
from core_read import read_run,read_catalog
from enterprise_proxy_product_worker_campaign import local_relays,read_completed_workflow
import hmac

def checked_file(p):
    require(p.is_file() and not p.is_symlink() and p.resolve()==p and p.stat().st_nlink==1,
            "existing private database required")
    return p

def hashes(root,cases):
    expected=[root/"enterprise-e2"/"world.sqlite3"]
    targets={c["target_id"] for c in cases}
    require(len(targets)==6 and all(re.fullmatch(r"[a-f0-9]{32}",x) for x in targets),"target inventory")
    for target in sorted(targets):
        expected.extend(root/target/name for name in ("authority.db","witness.db","admission.db"))
    require(set(root.rglob("*.db"))|set(root.rglob("*.sqlite3"))==set(expected),"unexpected database inventory")
    return {str(p.relative_to(root)):hashlib.sha256(checked_file(p).read_bytes()).hexdigest() for p in expected}

def replay(report_path):
    require(os.environ.get("ENTERPRISE_PROXY_REPLAY_ONLY")=="1"
            and not any(k in os.environ for k in ("V3_ENTERPRISE_PROXY_ACTIVITY_TOKEN","V3_ENTERPRISE_PROXY_READBACK_TOKEN","ENTERPRISE_PROXY_OWNER_INTERNAL_LAB")),"replay-only process required")
    sha=os.environ["V3_CLIENT_SOURCE_SHA"];token=os.environ["V3_LAB_TOKEN"]
    require(re.fullmatch(r"[a-f0-9]{40}",sha) and re.fullmatch(r"[a-f0-9]{64}",token),"source identity")
    report=json.loads(report_path.read_text())
    require(report["source_sha"]==sha and report["result"]=="PASS_SOURCE_ENTERPRISE_PROXY_WORKER_COMPARISON"
            and report["runs"]==12 and report["evidence"]==42 and report["completed"]==6
            and report["owner_free_readback_qualified"] is True and report["production_authorized"] is False
            and report["learn_reference_count"]==3 and report["learn_negative_reference_count"]==3,
            "complete prior report required")
    cases=report["cases"];root=Path("/state/enterprise-proxy")
    require(len(cases)==6 and all(c["result"]=="PASS" for c in cases),"complete cases required")
    before=hashes(root,cases)
    clock=EnterpriseClock.open_historical(root)
    cp,tp,ep=18110,18111,18112
    graph=Graph(get(tp,"/api/twin/graph"))
    def reader(kind):
        def read(rid):
            core,ctx=dynamic_context(cp,token,rid,tp,ep,ROOTS[kind],include_signals=True)
            enriched=read_run(cp,token,rid,include_ingestion_scenario=True)
            require({k:v for k,v in enriched["run"].items() if k!="scenario_id"}==core["run"]
                    and {k:v for k,v in enriched.items() if k!="run"}=={k:v for k,v in core.items() if k!="run"},"Core projection changed")
            return enriched,ctx
        return read
    results=[]
    for case in cases:
        rid,review_id,aid,kind,target=(case[k] for k in ("run_id","review_id","admission_id","incident_type","target_id"))
        directory=root/target
        def readonly(p=directory/"admission.db"):return sqlite3.connect(checked_file(p).as_uri()+"?mode=ro",uri=True)
        key=hmac.new(bytes.fromhex(token),f"enterprise-proxy:{sha}:{target}".encode(),hashlib.sha256).hexdigest()
        read=reader(kind)
        with ExitStack() as stack:
            authority=stack.enter_context(closing(open_existing(checked_file(directory/"authority.db"))))
            witness=stack.enter_context(closing(open_existing(checked_file(directory/"witness.db"))))
            guard=GuardedEnterpriseProxyPublisher(authority,witness,("synthetic-demo",ROOTS[kind],"COLLECTOR-enterprise-proxy"),key,0,graph)
            j=EnterpriseProxyHistoryReader(readonly,clock=clock,review_id=review_id,run_id=rid,read_context=read,publication_guard=guard)
            review=InvocationLedger.enterprise_preaction_snapshot(clock,read,rid,review_id)
            action=j.read_fixture_action(aid);verify=j.read_fixture_verify(aid)
            comparison=read_persisted_comparison(j,aid,read)
            require(action==case["action"] and verify==case["verify"] and comparison==case["comparison"]
                    and review["receipt_sha256"]==case["review"]["receipt_sha256"] and review["binding"]==case["review"]["binding"],"historical receipt changed")
            historical={"action_sha256":digest(action),"verify_sha256":verify["receipt_sha256"],
                "review_sha256":review["receipt_sha256"],"publication":guard.verify_committed(review,read),
                "admission":j.read(aid),"comparison_sha256":comparison["comparison_sha256"]}
            require(historical==case["historical"],"historical binding changed")
            actual,history=asyncio.run(read_completed_workflow(rid))
            require(actual==action and history==case["temporal_history"],"Temporal history changed")
            def temporal(original):
                require(original==rid,"foreign workflow")
                fresh,proof=asyncio.run(read_completed_workflow(original))
                require(fresh==actual and proof==history,"Temporal reference changed")
                return fresh,proof
            learned=None
            if comparison["component_verdict"]=="RECOVERED":
                learned=verify_existing_enterprise_proxy_reference(j,aid,read_workflow=temporal)
                require(case["learn"]=={"state":"REFERENCES_ONLY","record":learned,"case_sha256":digest(learned)},"Learn replay changed")
            else:
                require(case["learn"]=={"state":"NO_LOCAL_REFERENCE"},"unexpected negative reference")
                for run in (rid,comparison["comparison_run_id"]):
                    require(catalog_for_run(clock,run)["cases"]==[],"negative outcome has learned success")
            results.append({"learn_case_sha256":digest(learned) if learned else None,"run_id":rid,"comparison_run_id":comparison["comparison_run_id"],
                            "admission_id":aid,"verdict":comparison["component_verdict"],
                            "historical_sha256":digest(historical),"history_sha256":history["history_sha256"]})
    runs={x[k] for x in results for k in ("run_id","comparison_run_id")}
    require(len(runs)==12 and runs<={x["run_id"] for x in read_catalog(cp,token)["items"]},"catalogue scope")
    require(sum(c["learn_case_sha256"] is not None for c in results)==3,"Learn inventory")
    require(hashes(root,cases)==before,"SQLite contents changed during historical replay")
    return {"classification":"SOURCE_ENTERPRISE_PROXY_REPLAY_ONLY","source_sha":sha,"result":"PASS",
            "publication_sha256":digest(report),"database_sha256":before,"cases":results,
            "runs":12,"evidence":42,"temporal_histories":6,"learn_references":3,"negative_references":0,"new_submissions_by_reader":0,
            "new_inferences_by_reader":0,"new_actions_by_reader":0,"production_authorized":False}

if __name__=="__main__":
    require(len(sys.argv)==2,"prior report path required")
    with local_relays(False):
        print(json.dumps(replay(Path(sys.argv[1])),sort_keys=True))
