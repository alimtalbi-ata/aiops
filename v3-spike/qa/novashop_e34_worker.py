"""Physical E34 S3 Worker and private Verify campaign, hosted disposable LAB.
Admission, effect, independent observations and operator cleanup remain distinct.
A recovered private Verify receipt is not a product Verify/Learn authorization.
"""
import argparse
from contextlib import closing, nullcontext
from types import SimpleNamespace
from unittest.mock import patch
from datetime import datetime
import subprocess
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import time
from uuid import uuid4
from novashop_s3_campaign import checked_service,scale,wait_state,wait_media,probe,exec_media,KEYS
from novashop_redis_campaign import preflight,catalog_probe,order
from novashop_s3_preaction import identity,prepare,scale_only_transition
from novashop_lab import collect
from novashop_s3_admission import LiveS3Owner,NovaShopAdmissionJournal,require
from novashop_s3_evidence import EvidencePublisher
from novashop_s3_review import ReviewJournal,RESERVE_NS,PROMPT
from novashop_s3_verify import VerifyJournal
from policy.lab_autonomy import digest
from novashop_twin_campaign import port
from model_attestation import SPECS,attest

def fresh_recovery_sample(completed_at,*,timeout=20,reader=collect,clock=time.monotonic,pause=time.sleep):
    """Do not reuse a healthy metric from before the accepted Worker effect."""
    completed=datetime.fromisoformat(completed_at).timestamp()
    end=clock()+timeout
    while clock()<end:
        row=reader("NOVASHOP_S3_DOWN")
        if (row["value"]==1 and row["triggered"] is False
                and row["oldest_sample_at"]>=completed):
            return row
        pause(1)
    raise ValueError("no fresh post-effect S3 sample")

def reread_history(worker,rid):
    from novashop_worker_lab import HISTORY_SCRIPT,worker_identity
    require(worker_identity()==worker)
    raw=subprocess.check_output(["docker","exec",worker["container_id"],"python","-c",HISTORY_SCRIPT,rid],timeout=35)
    require(len(raw)<=65536)
    return json.loads(raw)

def run(args):
    require(os.getenv("GITHUB_ACTIONS")=="true" and os.getenv("RUNNER_ENVIRONMENT")=="github-hosted")
    component=bool(args.component_fixture)
    require(component==(os.getenv("NOVASHOP_E34_COMPONENT_FIXTURE")=="1"))
    require(args.learn==(os.getenv("NOVASHOP_E34_LEARN")=="1"))
    require(not args.learn or (args.worker and not component))
    closure_readback=getattr(args,"closure_readback",False)
    require(closure_readback==(os.getenv("NOVASHOP_E34_CLOSURE_READBACK")=="1"))
    require(not closure_readback or (args.worker and not component and (not args.learn or getattr(args,"persist_original",False)) and args.oci_bundle is not None))
    signed_read=getattr(args,"signed_read",False)
    signed_persist=getattr(args,"signed_persist",False)
    require(signed_persist==(os.getenv("NOVASHOP_E34_SIGNED_PERSIST")=="1"))
    require(not signed_persist or signed_read)
    require(signed_read==(os.getenv("NOVASHOP_E34_SIGNED_READ")=="1"))
    require(not signed_read or (args.worker and args.learn and not component and not closure_readback
                               and not getattr(args,"persist_original",False) and args.oci_bundle is not None))
    persist_original=getattr(args,"persist_original",False)
    require(persist_original==(os.getenv("NOVASHOP_E34_PERSIST_ORIGINAL")=="1"))
    require(not persist_original or closure_readback)
    if component:
        require(args.worker and args.analyst_port is None and args.critic_port is None)
        ports=[]
    else:
        require(type(args.analyst_port) is int and type(args.critic_port) is int and args.analyst_port!=args.critic_port)
        ports=[args.analyst_port,args.critic_port]
        require(all(1024<=p<=65535 for p in ports))
    out={"classification":"NOVASHOP_E34_PHYSICAL_PREACTION_LAB","source_sha":os.environ["GITHUB_SHA"],
         "result":"FAIL","phase":"PREPARE","production_authorized":False,"aiops_worker_executed":False,
         "action_owner":"EXPLICIT_DISPOSABLE_CI_OPERATOR_CLEANUP","aiops_verify_attested":False,
         "policy_admission_issued":False,"policy_admission_consumed":False,"learn_eligible":False,
         "prompt_version":PROMPT,"reserved_budget_ms":RESERVE_NS//1_000_000,
         "model_mode":"DETERMINISTIC_COMPONENT_FIXTURE" if component else "PINNED_REAL_MODELS",
         "real_model_invocations":0,"fixture_model_invocations":0,
         "private_learn_result":"NOT_REQUESTED" if not args.learn else "NOT_ELIGIBLE"}
    def save():
        tmp=args.report.with_suffix(".tmp")
        tmp.write_text(json.dumps(out,indent=2,sort_keys=True)+"\n")
        tmp.replace(args.report)
    def phase(name):
        out["phase"]=name;save()
    save()
    oci_install=None
    pin=None
    oci_fields=(args.oci_bundle,args.oci_root,args.oci_source,args.oci_producer,args.oci_key_sha)
    if any(x is not None for x in oci_fields):
        require(all(x is not None for x in oci_fields) and args.worker and not component)
        phase("VERIFIED_OCI_INSTALL")
        from novashop_oci_owner import VerifiedOCIInstall
        oci_install=VerifiedOCIInstall(args.oci_bundle,args.oci_root,source=args.oci_source,
                                       producer=args.oci_producer,key_sha=args.oci_key_sha)
        pin=oci_install.pin
        provenance=oci_install.provenance()
        require(os.environ.get("V3_NOVASHOP_OCI_S3_IMAGE")==pin
                and os.environ.get("V3_NOVASHOP_OCI_BOM_SHA256")==provenance["bom_sha256"])
        out["oci_install"]=provenance
        save()
    else:
        require("V3_NOVASHOP_OCI_S3_IMAGE" not in os.environ and "V3_NOVASHOP_OCI_BOM_SHA256" not in os.environ)
        preflight()
    def read_service():
        if oci_install is None:return checked_service()
        from novashop_redis_campaign import service
        return service("novashop_s3")
    def target(row):
        return identity(row,expected_oci_image=pin)
    def operator_scale(sid,n):
        if oci_install is None:return scale(sid,n)
        from novashop_redis_campaign import docker
        row=oci_install.check(1-n)
        require(row["ID"]==sid)
        docker("service","scale","--detach=true",sid+"="+str(n))
    worker=None
    if args.worker:
        from novashop_worker_lab import worker_identity,call_worker,preflight_owner_bridge,preflight_worker_profile
        worker=worker_identity()
        require(call_worker(worker,"GET","/health")["readiness_activity_verified"] is True)
        out["classification"]="NOVASHOP_E34_PHYSICAL_WORKER_COMPONENT_FIXTURE" if component else "NOVASHOP_E34_PHYSICAL_WORKER_LAB"
        out["worker_network_id"]=worker["network_id"]
        phase("WORKER_PROFILE_PREFLIGHT")
        out["worker_profile_preflight"]=preflight_worker_profile(worker)
        save()
        phase("OWNER_BRIDGE_PREFLIGHT")
        out["owner_bridge_preflight"]=preflight_owner_bridge(worker)
        save()
    cp,ep=port("core",810),port("evidence",812)
    token=os.environ["V3_LAB_TOKEN"]
    signed_boot=None
    if signed_read:
        phase("SIGNED_POSTGRES_PREFLIGHT")
        import sys
        release=Path(__file__).resolve().parents[1]/"kit/release-lab"
        if str(release) not in sys.path:sys.path.insert(0,str(release))
        from dual_signed_lab import _aiops_pin
        from novashop_e34_signed_boot import _SignedBootWitness
        from novashop_signed_distribution import docker
        root=Path(os.environ["RUNNER_TEMP"])/"dual-lab"
        source,producer,_,bom_sha=_aiops_pin(not signed_persist,terminal=signed_persist)
        imported=json.loads((root/"dual-import.json").read_text())
        runtime=json.loads((root/"runtime-bom.json").read_text())
        require(args.oci_root==root/"nova" and imported["result"]=="PASS"
                and imported["aiops_source"]==runtime["source_sha"]==source
                and imported["aiops_bom"]==bom_sha
                and imported["consumer_daemon_id"]==docker("info","--format","{{.ID}}")
                and imported["consumer_daemon_id"]!=producer
                and imported["consumer_daemon_id"]==oci_install.provenance()["consumer_daemon_id"]
                and all(imported["aiops_manifests"][k]==v["manifest_digest"] for k,v in runtime["images"].items()))
        signed_boot=_SignedBootWitness(runtime,expected_source=source,
                        expected_daemon=imported["consumer_daemon_id"],e34_ports={"core":cp,"evidence":ep})
        out["signed_boot"]={"source_sha":source,"installation_sha256":signed_boot.confirm(),
                            "production_authorized":False}
        save()
    if persist_original:
        phase("SOURCE_POSTGRES_PREFLIGHT")
        from novashop_s3_source_db import SourceDatabaseBoot
        source_db=SourceDatabaseBoot(socket_dir=Path(os.environ["V3_ROOT"])/"db-socket",core_port=cp,evidence_port=ep)
        source_db.confirm()
        with closing(source_db.connect()):
            pass
    if component:
        from novashop_e34_component_fixture import MODELS,response
        models=[]
        providers=[{"endpoint":f"http://127.0.0.1:{18001+i}/v1/chat/completions","model":name} for i,name in enumerate(MODELS)]
        model_context=patch("novashop_s3_review.call",side_effect=response)
    else:
        models=[attest(p,*spec) for p,spec in zip(ports,SPECS)]
        providers=[{"endpoint":f"http://127.0.0.1:{p}/v1/chat/completions","model":spec[0]} for p,spec in zip(ports,SPECS)]
        model_context=nullcontext()
    out["models"]=models
    args.report.parent.mkdir(parents=True,exist_ok=True)
    dbpath=args.report.parent/"e34.sqlite3"
    require(not dbpath.exists())
    def connect():return sqlite3.connect(dbpath,timeout=2)
    review=ReviewJournal(connect)
    verify=VerifyJournal(connect,expected_oci_image=pin) if worker is not None else None
    marker="products/1/e34-"+uuid4().hex+".txt";content=("E34 persistence "+uuid4().hex).encode()
    exec_media(["put-stdin",marker],content)
    healthy=wait_media(200);witness=probe(marker)[0]
    require(witness["sha256"]==hashlib.sha256(content).hexdigest())
    order_key=str(uuid4());original_order=order(order_key)["body"]
    baseline_service=checked_service() if oci_install is None else oci_install.check(1)
    baseline={"target":target(baseline_service),"s3":wait_state("NOVASHOP_S3_DOWN",False)}
    require(baseline["target"]["replicas"]==1)
    sid=baseline["target"]["service_id"]
    out["baseline"]=baseline
    out["physical_baseline"]={"media":healthy,"persistent_witness":witness,"order":original_order}
    if verify is not None:
        baseline_sha=verify.capture_baseline(lambda:{"target":baseline["target"],**out["physical_baseline"],"observed_at_ns":time.time_ns()})
        out["verify_baseline_sha256"]=baseline_sha
        save()
    fault_start=time.monotonic_ns()
    phase("FAULT_INJECTION")
    try:
        operator_scale(sid,0)
        wait_state("NOVASHOP_S3_DOWN",True,timeout=40)
        wait_media(503,timeout=30)
        def physical_probe():
            before=scale_only_transition(baseline_service,read_service() if oci_install is None else oci_install.check(0),expected_oci_image=pin)
            require(before["service_id"]==sid and before["replicas"]==0)
            # Independent HTTP checks in parallel. No retry in a live review.
            with ThreadPoolExecutor(max_workers=3) as pool:
                media=list(pool.map(lambda key:probe(key,503)[0],KEYS))
            s3=collect("NOVASHOP_S3_DOWN");pg=collect("NOVASHOP_POSTGRES_DOWN")
            return prepare(baseline["target"],before,s3,pg,media,scale_only_transition(baseline_service,read_service(),expected_oci_image=pin),now=int(time.time()),expected_oci_image=pin)
        phase("LIVE_OWNER")
        owner=LiveS3Owner(physical_probe,expected_oci_image=pin)
        out["fault_to_owner_ms"]=round((time.monotonic_ns()-fault_start)/1e6,3)
        out["observation"]=owner.original()
        phase("PUBLISH_AND_REVIEW")
        publisher=EvidencePublisher(owner,baseline,connect,cp,token,ep)
        started=time.monotonic_ns()
        with model_context:
            result=review.execute(owner,publisher,*providers,read_exact=publisher.read_exact)
        out["review"]=result
        count=len(result["review"]["invocations"])
        out["fixture_model_invocations" if component else "real_model_invocations"]=count
        out["publish_review_ms"]=round((time.monotonic_ns()-started)/1e6,3)
        phase("POLICY")
        remaining=owner.deadline()-time.monotonic_ns()
        out["remaining_before_policy_ms"]=round(remaining/1e6,3)
        if result["review"]["state"]!="OBSERVATION_SUPPORTED" or remaining<RESERVE_NS:
            out["policy_disposition"]="HITL_REQUIRED"
            out["policy_disposition_reason"]=("ADVISORY_NOT_SUPPORTED" if result["review"]["state"]!="OBSERVATION_SUPPORTED" else "INSUFFICIENT_REMAINING_BUDGET")
            save()
        else:
            journal=NovaShopAdmissionJournal(connect,owner=owner,
                load_verified=lambda rid:review.read(rid,owner,publisher.read_exact),enabled=lambda:True)
            admission=journal.issue(result["review"]["review_id"])
            out["admission"]=journal.read(admission["admission_id"])
            out["policy_admission_issued"]=True
            out["remaining_budget_ms"]=round((owner.deadline()-time.monotonic_ns())/1e6,3)
            out["policy_disposition"]="LAB_ADMISSION_ISSUED_NO_EFFECT"
            save()
            if worker is not None:
                from novashop_s3_owner_http import owner_server
                from novashop_s3_effect import read_effect
                from novashop_worker_lab import execute_worker
                phase("WORKER")
                binding=out["admission"]["record"]["binding"]
                action_args={**admission,"review_id":binding["review_id"],"plan_sha256":binding["plan_sha256"]}
                enabled=lambda:os.getenv("NOVASHOP_S3_EFFECT_LAB")=="1"
                phase("WORKER_OWNER_BIND")
                with owner_server(journal,admission["admission_id"],gateway=worker["gateway"],worker_ip=worker["worker_ip"],
                                  action_token=os.environ["V3_NOVASHOP_ACTIVITY_TOKEN"],read_token=os.environ["V3_NOVASHOP_READBACK_TOKEN"],enabled=enabled,oci_install=oci_install):
                    phase("WORKER_SUBMIT_AND_HISTORY")
                    submitted,history=execute_worker(worker,binding["run_id"],action_args)
                phase("WORKER_RECEIPT_READBACK")
                receipt=read_effect(journal,admission["admission_id"])
                require(history["result"]==receipt and history["workflow_id"]==binding["run_id"]
                        and history["activity_attempt"]==history["maximum_attempts"]==1)
                out["worker_submission"]=submitted
                out["temporal_history"]={k:v for k,v in history.items() if k!="result"}
                out["worker_effect"]=receipt;out["worker_effect_sha256"]=digest(receipt)
                out["admission_after"]=journal.read(admission["admission_id"])
                require(out["admission_after"]["consumed_at"] is not None)
                out["policy_admission_consumed"]=True;out["aiops_worker_executed"]=True
                out["action_owner"]="TEMPORAL_PRODUCT_WORKER_PRIVATE_OWNER"
                out["policy_disposition"]="LAB_ADMISSION_CONSUMED_EFFECT_ACCEPTED"
                save()
    except Exception as exc:
        # Fixed stage and exception class, not arbitrary transport output.
        out["failure_phase"]=out["phase"];out["failure_type"]=type(exc).__name__
        if isinstance(exc,OSError):out["failure_errno"]=exc.errno
        from novashop_worker_lab import WorkerHTTPRejected, WorkerHistoryReadTimeout
        if isinstance(exc,WorkerHTTPRejected):out["worker_http_status"]=exc.status
        if isinstance(exc,WorkerHistoryReadTimeout):
            out["worker_submission"]=exc.submission
            out["worker_history_verified"]=False
            out["policy_disposition"]="WORKER_ACCEPTED_HISTORY_UNCONFIRMED"
            # One independent read of the original persisted owner journal. No second POST,
            # no retry of the effect, no authority to Verify or Learn from this receipt alone.
            try:
                from novashop_s3_effect import read_effect
                after=journal.read(admission["admission_id"])
                accepted=read_effect(journal,admission["admission_id"])
                require(after["record"]["binding"]["run_id"]==exc.submission["run_id"]
                        and after["consumed_at"] is not None
                        and accepted["admission_id"]==admission["admission_id"]
                        and accepted["binding"]==after["record"]["binding"]
                        and accepted["status"]=="SERVICE_UPDATE_ACCEPTED"
                        and accepted["production_authorized"] is False)
                out["policy_admission_consumed"]=True
                out["owner_effect_accepted_no_history"]=True
                out["unverified_worker_effect_sha256"]=digest(accepted)
                out["policy_disposition"]="LAB_ADMISSION_CONSUMED_EFFECT_ACCEPTED_HISTORY_UNCONFIRMED"
            except Exception:
                out["owner_effect_accepted_no_history"]=False
        save()
    finally:
        phase("CLEANUP_CHECK")
        current=target(read_service())
        require(current["service_id"]==sid)
        if current["replicas"]==0:
            out["operator_cleanup_performed"]=True
            operator_scale(sid,1)
        else:
            out["operator_cleanup_performed"]=False
            if not out["aiops_worker_executed"]:out["action_owner"]="UNATTRIBUTED_OR_AMBIGUOUS_EFFECT"
        save()
    phase("PHYSICAL_READBACK")
    if out["aiops_worker_executed"] and not out["operator_cleanup_performed"]:
        phase("PRIVATE_VERIFY")
        def measure():
            expected=receipt["after_target"]
            require(target(read_service())==expected)
            wait_state("NOVASHOP_S3_DOWN",False,timeout=75)
            media=wait_media(200,timeout=45)
            witness_after=probe(marker)[0]
            replay=order(order_key,original_order)
            catalog=catalog_probe()
            s3=fresh_recovery_sample(receipt["completed_at"])
            after_target=target(read_service())
            require(after_target==expected)
            return {"target":after_target,"s3":s3,"media":media,"persistent_witness":witness_after,
                    "order_replay":replay,"catalog":catalog,"observed_at_ns":time.time_ns()}
        try:
            # First read and final re-read both use actual Temporal server history.
            v=verify.verify(journal,admission["admission_id"],baseline_sha,
                read_original=publisher.read_exact,read_history=lambda:reread_history(worker,binding["run_id"]),
                measure=measure,operator_cleanup=out["operator_cleanup_performed"])
            out["private_verify"]=v
            out["private_verify_sha256"]=digest(v)
            out["worker_physical_readback"]=v["measurements"]
            out["physical_recovery_verified_by_campaign"]=v["status"]=="RECOVERED"
            out["private_verify_attested"]=True
            save()
            if closure_readback and not args.learn:
                phase("PRIVATE_CLOSURE_ACQUISITION")
                from novashop_s3_closure_acquire import acquire_live
                out["closure_acquisition"]=acquire_live(installation=oci_install,publisher=publisher,
                    journal=journal,verify=verify,worker=worker,admission_id=admission["admission_id"],
                    run_id=binding["run_id"])
            else:
                phase("VERIFY_EVIDENCE")
                from novashop_s3_verify_evidence import ComparisonPublisher
                comparison=ComparisonPublisher(verify,journal,connect,cp,token,ep,publisher.read_exact)
                out["verify_comparison"]=comparison.publish(admission["admission_id"])
            save()
        except Exception as exc:
            out["failure_phase"]=out["phase"]
            out["failure_type"]=type(exc).__name__
            save()
    else:
        restored=wait_state("NOVASHOP_S3_DOWN",False)
        media=wait_media(200);after=probe(marker)[0]
        replay=order(order_key,original_order)
        require([(x["key"],x["sha256"]) for x in healthy]==[(x["key"],x["sha256"]) for x in media] and after["sha256"]==witness["sha256"])
        catalog_probe()
        out["operator_recovery"]={"s3":restored,"media":media,"persistent_witness":after,"order_replay":replay}
    if oci_install is not None:
        phase("OCI_FINAL_TASKS")
        try:
            out["oci_final_tasks"]=oci_install.final_tasks()
            require(sum(r["replicas"] for r in out["oci_final_tasks"].values())==11)
            save()
        except Exception as exc:
            out["failure_phase"]=out["phase"];out["failure_type"]=type(exc).__name__
            save()
    out["model_digests_unchanged"]=None if component else [attest(p,*spec) for p,spec in zip(ports,SPECS)]==models
    model_ok=(out["fixture_model_invocations"]==2 and out["real_model_invocations"]==0) if component else out["model_digests_unchanged"] is True
    if out["policy_admission_issued"] and model_ok and "failure_phase" not in out and (not args.worker or out.get("physical_recovery_verified_by_campaign") is True):
        out["result"]="PASS_COMPONENT_ONLY" if component else "PASS"
    if args.learn and out["result"]=="PASS":
        phase("PRIVATE_LEARN")
        try:
            from novashop_s3_learn import remember_novashop
            from autonomous_resolution_memory import catalog_for_run
            clock=SimpleNamespace(connect=connect)
            learned=remember_novashop(clock,out,connect=connect,journal=journal,verify=verify,comparison=comparison,
                read_original=publisher.read_exact,
                read_history=lambda:reread_history(worker,binding["run_id"]),
                read_models=lambda:[attest(port,*spec) for port,spec in zip(ports,SPECS)])
            source=catalog_for_run(clock,learned["source_run_id"])
            comparison_catalog=catalog_for_run(clock,learned["comparison_run_id"])
            expected=[{"case":learned,"case_sha256":digest(learned)}]
            require(source["cases"]==comparison_catalog["cases"]==expected)
            out["private_learn"]={"case":learned,"case_sha256":digest(learned),
                "source_catalog":source,"comparison_catalog":comparison_catalog}
            out["private_learn_result"]="PASS"
            save()
        except Exception as exc:
            out["private_learn_result"]="FAIL"
            out["learn_failure_type"]=type(exc).__name__
            save()
    if signed_read and out["result"]=="PASS" and out["private_learn_result"]=="PASS":
        phase("SIGNED_CORE_TERMINAL" if signed_persist else "SIGNED_CORE_READ_ONLY")
        try:
            from novashop_s3_signed_read_bridge import _prepare_signed_original
            out["signed_core_read"]=_prepare_signed_original(signed_boot,persist=signed_persist,installation=oci_install,publisher=publisher,
                journal=journal,verify=verify,worker=worker,admission_id=admission["admission_id"],run_id=binding["run_id"])
            plan=out["signed_core_read"]["plan"]
            require(plan["proposed_transitions"]==["RUNNING","RESOLVED"] and plan["component_verdict"]=="RECOVERED")
            out["signed_core_read_result"]="PASS"
            if signed_persist:
                from core_read import read_run
                from autonomous_resolution_memory import load
                terminal=out["signed_core_read"]["readback"]
                rec=terminal["recorded"]
                observed=read_run(cp,token,rec["run_id"],include_ingestion_scenario=True)
                require(observed["run"]=={"run_id":rec["run_id"],"incident_id":rec["incident_id"],
                    "mode":"DEMO","status":"RESOLVED","scenario_id":"CI-INGEST"}
                    and observed["production_authorized"] is False
                    and terminal["postgres_status"]=="RESOLVED" and terminal["version"]==rec["final_version"])
                persisted=out["private_learn"]
                require(load(clock,persisted["case"]["case_id"])==persisted["case"]
                        and catalog_for_run(clock,rec["run_id"])==persisted["source_catalog"]
                        and catalog_for_run(clock,persisted["case"]["comparison_run_id"])==persisted["comparison_catalog"])
                out["signed_terminal_result"]="PASS"
                out["signed_terminal_core_status"]=observed["run"]["status"]
            save()
        except Exception as exc:
            out["signed_core_read_result"]="FAIL"
            out["signed_core_read_failure_type"]=type(exc).__name__
            if signed_persist:out["signed_terminal_result"]="FAIL"
            save()
    if persist_original and out["result"]=="PASS" and (not args.learn or out["private_learn_result"]=="PASS"):
        try:
            if args.learn:
                from autonomous_resolution_memory import load
                persisted=out["private_learn"]
                require(load(clock,persisted["case"]["case_id"])==persisted["case"]
                        and digest(persisted["case"])==persisted["case_sha256"]
                        and persisted["case"]["source_run_id"]==binding["run_id"]
                        and persisted["case"]["verification_sha256"]==digest(v))
            phase("PRIVATE_CORE_CLOSURE")
            from core_read import read_run
            from novashop_s3_closure_live_bridge import _reconcile_original
            rid=binding["run_id"]
            with closing(source_db.connect()) as conn:
                terminal=_reconcile_original(conn,source_db.peer,source_db.confirm,installation=oci_install,publisher=publisher,
                    journal=journal,verify=verify,worker=worker,admission_id=admission["admission_id"],run_id=rid)
            out["terminal_reconciliation"]=terminal
            save()
            p=terminal["core"]
            observed=read_run(cp,token,rid,include_ingestion_scenario=True)
            key="e34-closure:"+p["idempotency_key"].removeprefix("E34-RECONCILE-")
            with closing(source_db.connect()) as reloaded:
                db=reloaded.execute("SELECT status,version,incident_id FROM aiops.runs WHERE run_id=%s",(rid,)).fetchone()
                events=reloaded.execute(
                    "SELECT event_type,status,evidence_ids,payload FROM aiops.run_events WHERE run_id=%s AND event_key IN (%s,%s) ORDER BY sequence",
                    (rid,key,key+":start")).fetchall()
            expected=p["terminal_status"]
            evidence=[e["evidence_id"] for e in v["original_evidence"]]
            require(p["idempotent"] is False and p["core_write_performed"] is True
                    and db==(expected,p["final_version"],p["incident_id"])
                    and observed["run"]=={"run_id":rid,"incident_id":p["incident_id"],"mode":"DEMO",
                                          "status":expected,"scenario_id":"CI-INGEST"}
                    and observed["production_authorized"] is False
                    and len(events)==2 and events[0][:3]==("STATE_TRANSITION","RUNNING",evidence)
                    and events[1][:3]==("E34_TERMINAL_RECONCILED",expected,evidence)
                    and events[1][3]=={k:x for k,x in p.items() if k!="idempotent"}
                    and source_db.confirm())
            out["original_run_readback"]={"run_id":rid,"incident_id":p["incident_id"],"core_status":observed["run"]["status"],
                 "postgres_status":db[0],"version":db[1],"event_types":[e[0] for e in events],"evidence_ids":evidence}
            if args.learn:
                # The immutable Learn snapshot was verified before the terminal
                # transition. Do not reread CREATED as though it were still live.
                require(load(clock,persisted["case"]["case_id"])==persisted["case"]
                        and catalog_for_run(clock,binding["run_id"])==persisted["source_catalog"]
                        and catalog_for_run(clock,persisted["case"]["comparison_run_id"])==persisted["comparison_catalog"])
            out["private_core_closure_result"]="PASS"
            save()
        except Exception as exc:
            out["private_core_closure_result"]="FAIL"
            out["closure_failure_type"]=type(exc).__name__
            save()
    phase("COMPLETE")
    # Keep physical verdict independently readable even if subsequent Learn fails.
    return int(out["result"] not in ("PASS","PASS_COMPONENT_ONLY")
               or (args.learn and out["private_learn_result"]!="PASS")
               or (persist_original and out.get("private_core_closure_result")!="PASS")
               or (signed_read and out.get("signed_core_read_result")!="PASS")
               or (signed_persist and out.get("signed_terminal_result")!="PASS"))
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--analyst-port",type=int);p.add_argument("--critic-port",type=int)
    p.add_argument("--component-fixture",action="store_true")
    p.add_argument("--learn",action="store_true")
    p.add_argument("--closure-readback",action="store_true")
    p.add_argument("--persist-original",action="store_true")
    p.add_argument("--signed-read",action="store_true")
    p.add_argument("--signed-persist",action="store_true")
    p.add_argument("--report",type=Path,required=True)
    p.add_argument("--worker",action="store_true")
    p.add_argument("--oci-bundle",type=Path);p.add_argument("--oci-root",type=Path)
    p.add_argument("--oci-source");p.add_argument("--oci-producer");p.add_argument("--oci-key-sha")
    raise SystemExit(run(p.parse_args()))
