"""Actual rootless Core/Twin/Evidence transport, with fixture or pinned real model pair.

No Worker/Temporal execution, causal recovery or L4 evidence.
The local owner process is retained for historical journal access; services
are stopped and restarted with the same container identities.
"""
import json
import os
import sqlite3
import subprocess
import sys
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch
from dependency_component_archive import ROOTS,digest,require
from dependency_preaction import PreactionOwner
from dependency_preaction_integrated import guard_databases
from dependency_guarded_publication import GuardedReviewPublisher
from dependency_admission_journal import DependencyAdmissionJournal
from dependency_verify_evidence import publish_comparison,bind_comparison
from lab_service_dependency_fixtures import DependencyFixture
from ai_invocation_ledger import InvocationLedger
from core_ingest import create_and_persist
from core_read import read_run
from lab_context import get,dynamic_context
from enterprise_context import Graph,normalize
from multidomain_capacity_persistence import port
from dependency_policy_preflight import prepare_admission_input
from model_attestation import SPECS,attest
from time import monotonic_ns
from test_dependency_preaction_review import A,C,fake

def qualify(report_path,model_ports=None):
    require(os.environ.get("GITHUB_ACTIONS")=="true"
            and os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted"
            and os.environ.get("V3_ROOT")=="/tmp/aiops-v3-ci","disposable hosted LAB required")
    sha=subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip()
    require(sha==os.environ.get("GITHUB_SHA"),"source mismatch")
    require("name=rootless" in subprocess.check_output(["docker","info","--format","{{json .SecurityOptions}}"],text=True),
            "rootless required")
    cp,tp,ep=port("core",810),port("twin",811),port("evidence",812)
    token=os.environ["V3_LAB_TOKEN"]
    root=Path(os.environ["V3_ROOT"])
    guard_root=root/"e32-verify-service"
    guard_root.mkdir(mode=0o700,exist_ok=False)
    graph=Graph(get(tp,"/api/twin/graph"))
    ledger=InvocationLedger(str(root))
    report={"classification":"V3_E32_ACTUAL_SERVICES_LOCAL_FIXTURE_VERIFY",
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
    pending=[]
    with ExitStack() as stack:
        for kind,recover in ((k,r) for k in ROOTS for r in (True,False)):
            with DependencyFixture(kind) as target:
                repetition=1 if recover else 2
                authority,witness,scope,key=stack.enter_context(
                    guard_databases(guard_root,sha,repetition,kind,target.target_id,token,create=True))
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
                action=j.execute_fixture_once(args,execution_enabled=lambda:True)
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
                      "verification":stored,"comparison":comparison,
                      "durations_ns":{"review_and_publication":review_elapsed_ns,
                                      "local_action_with_admission":action_elapsed_ns,
                                      "verify_and_journal":verify_elapsed_ns}}
                report["cases"].append(case)
                pending.append((j,case))
                save()
        runs={rid for _,c in pending for rid in (c["comparison"]["original_run_id"],c["comparison"]["comparison_run_id"])}
        evidence={r["evidence_id"] for _,c in pending for k in ("original_evidence","comparison_evidence") for r in c["comparison"][k]}
        require(len(runs)==8 and len(evidence)==24 and len({c["target_id"] for _,c in pending})==4,
                "cross-case identity collision")
        compose=["docker","compose","-f","v3-spike/kit/compose.poc-source.yml",
                 "-f","v3-spike/kit/compose.capacity-lab.yml","-f",os.environ["CAPACITY_COMPOSE_OVERRIDE"]]
        def ids():
            return sorted(subprocess.check_output(compose+["ps","-q"],text=True).split())
        before=ids()
        require(len(before)==5,"unexpected service inventory")
        if model_ports is not None:
            subprocess.run(["docker","stop","v3-e32-a","v3-e32-c"],check=True,timeout=60)
            def models_off():
                for name in ("v3-e32-a","v3-e32-c"):
                    require(subprocess.check_output(["docker","inspect","--format","{{.State.Running}}",name],text=True).strip()=="false",
                            "model still running during historical readback")
            models_off()
            report["models_stopped_before_restart"]=True
            save()
        subprocess.run(compose+["stop","--timeout","20","core","twin","evidence","policy"],check=True)
        subprocess.run(compose+["stop","--timeout","20","postgres"],check=True)
        subprocess.run(compose+["up","--no-build","--no-recreate","--wait","--wait-timeout","300"],check=True)
        after=ids()
        require(before==after,"service identity changed")
        report["same_container_restart"]=True
        report["container_ids"]=after
        for j,c in pending:
            if model_ports is not None:models_off()
            # Closed owner: readback must neither measure nor submit actions.
            with patch.object(j._owner._target,"probe",side_effect=AssertionError("historical probe forbidden")),patch.object(j._owner._target,"restore",side_effect=AssertionError("historical action forbidden")):
                require(j.read_fixture_verify(c["admission_id"])==c["verification"],"journal readback changed")
                require(bind_comparison(j,c["admission_id"],c["comparison"]["comparison_run_id"],read_context)==c["comparison"],
                        "service readback changed")
            c["restart_readback"]="PASS"
            save()
        if model_ports is not None:
            models_off()
            require(report["real_model_invocations"]==8,"incomplete real model campaign")
            report["models_stopped_after_readback"]=True
        report.update(result=("PASS_REAL_MODELS_ACTUAL_SERVICES_LOCAL_ACTION_ONLY" if model_ports is not None
                      else "PASS_ACTUAL_SERVICES_LOCAL_FIXTURE_ONLY"),runs=len(runs),evidence=len(evidence),
                      recovered=sum(c["expected"]=="RECOVERED" for _,c in pending),
                      not_recovered=sum(c["expected"]=="NOT_RECOVERED" for _,c in pending),
                      restart_readbacks=len(pending),historical_probe_calls=0,historical_action_calls=0)
        save()
        print(json.dumps({k:v for k,v in report.items() if k not in ("cases","review_attempts","container_ids")},sort_keys=True))
        print(json.dumps({"case_metrics":[{"incident_type":c["incident_type"],"expected":c["expected"],
                     "durations_ns":c["durations_ns"],"restart_readback":c["restart_readback"]} for c in report["cases"]]},sort_keys=True))
    return True

if __name__=="__main__":
    require(len(sys.argv) in (2,4),"report path and optional two model ports required")
    ports=tuple(map(int,sys.argv[2:])) if len(sys.argv)==4 else None
    raise SystemExit(0 if qualify(Path(sys.argv[1]),ports) else 1)
