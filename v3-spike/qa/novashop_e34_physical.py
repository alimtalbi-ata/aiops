"""Physical E34 S3 preaction/admission experiment, hosted disposable LAB only.
Uses existing Swarm probes, Core/Evidence API and Policy journal. No Worker
effect: restoration is explicitly operator cleanup, even after admission.
"""
import argparse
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
from novashop_s3_preaction import identity,prepare
from novashop_lab import collect
from novashop_s3_admission import LiveS3Owner,NovaShopAdmissionJournal,require
from novashop_s3_evidence import EvidencePublisher
from novashop_s3_review import ReviewJournal,RESERVE_NS,PROMPT
from novashop_twin_campaign import port
from model_attestation import SPECS,attest

def run(args):
    require(os.getenv("GITHUB_ACTIONS")=="true" and os.getenv("RUNNER_ENVIRONMENT")=="github-hosted")
    require(args.analyst_port!=args.critic_port)
    ports=[args.analyst_port,args.critic_port]
    require(all(1024<=p<=65535 for p in ports))
    out={"classification":"NOVASHOP_E34_PHYSICAL_PREACTION_LAB","source_sha":os.environ["GITHUB_SHA"],
         "result":"FAIL","phase":"PREPARE","production_authorized":False,"aiops_worker_executed":False,
         "action_owner":"EXPLICIT_DISPOSABLE_CI_OPERATOR_CLEANUP","aiops_verify_attested":False,
         "policy_admission_issued":False,"policy_admission_consumed":False,"learn_eligible":False,
         "prompt_version":PROMPT,"reserved_budget_ms":RESERVE_NS//1_000_000}
    def save():
        tmp=args.report.with_suffix(".tmp")
        tmp.write_text(json.dumps(out,indent=2,sort_keys=True)+"\n")
        tmp.replace(args.report)
    def phase(name):
        out["phase"]=name;save()
    save()
    preflight()
    cp,ep=port("core",810),port("evidence",812)
    token=os.environ["V3_LAB_TOKEN"]
    models=[attest(p,*spec) for p,spec in zip(ports,SPECS)]
    providers=[{"endpoint":f"http://127.0.0.1:{p}/v1/chat/completions","model":spec[0]} for p,spec in zip(ports,SPECS)]
    out["models"]=models
    args.report.parent.mkdir(parents=True,exist_ok=True)
    dbpath=args.report.parent/"e34.sqlite3"
    require(not dbpath.exists())
    def connect():return sqlite3.connect(dbpath,timeout=2)
    review=ReviewJournal(connect)
    marker="products/1/e34-"+uuid4().hex+".txt";content=("E34 persistence "+uuid4().hex).encode()
    exec_media(["put-stdin",marker],content)
    healthy=wait_media(200);witness=probe(marker)[0]
    require(witness["sha256"]==hashlib.sha256(content).hexdigest())
    order_key=str(uuid4());original_order=order(order_key)["body"]
    baseline={"target":identity(checked_service()),"s3":wait_state("NOVASHOP_S3_DOWN",False)}
    require(baseline["target"]["replicas"]==1)
    sid=baseline["target"]["service_id"]
    out["baseline"]=baseline
    fault_start=time.monotonic_ns()
    phase("FAULT_INJECTION")
    try:
        scale(sid,0)
        wait_state("NOVASHOP_S3_DOWN",True,timeout=40)
        wait_media(503,timeout=30)
        def physical_probe():
            before=identity(checked_service())
            require(before["service_id"]==sid and before["replicas"]==0)
            # Independent HTTP checks in parallel. No retry in a live review.
            with ThreadPoolExecutor(max_workers=3) as pool:
                media=list(pool.map(lambda key:probe(key,503)[0],KEYS))
            s3=collect("NOVASHOP_S3_DOWN");pg=collect("NOVASHOP_POSTGRES_DOWN")
            return prepare(baseline["target"],before,s3,pg,media,identity(checked_service()),now=int(time.time()))
        phase("LIVE_OWNER")
        owner=LiveS3Owner(physical_probe)
        out["fault_to_owner_ms"]=round((time.monotonic_ns()-fault_start)/1e6,3)
        out["observation"]=owner.original()
        phase("PUBLISH_AND_REVIEW")
        publisher=EvidencePublisher(owner,baseline,connect,cp,token,ep)
        started=time.monotonic_ns()
        result=review.execute(owner,publisher,*providers,read_exact=publisher.read_exact)
        out["review"]=result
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
            # Do not consume: the Worker does not yet exist. Admission expires.
            save()
    except Exception as exc:
        # Fixed stage and exception class, not arbitrary transport output.
        out["failure_phase"]=out["phase"];out["failure_type"]=type(exc).__name__
        save()
    finally:
        phase("OPERATOR_CLEANUP")
        scale(sid,1)
    phase("PHYSICAL_READBACK")
    restored=wait_state("NOVASHOP_S3_DOWN",False)
    media=wait_media(200);after=probe(marker)[0]
    replay=order(order_key,original_order)
    require([(x["key"],x["sha256"]) for x in healthy]==[(x["key"],x["sha256"]) for x in media] and after["sha256"]==witness["sha256"])
    catalog_probe()
    out["operator_recovery"]={"s3":restored,"media":media,"persistent_witness":after,"order_replay":replay}
    out["model_digests_unchanged"]=[attest(p,*spec) for p,spec in zip(ports,SPECS)]==models
    if out["policy_admission_issued"] and out["model_digests_unchanged"] and "failure_phase" not in out:
        out["result"]="PASS"
    phase("COMPLETE")
    return int(out["result"]!="PASS")
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--analyst-port",type=int,required=True);p.add_argument("--critic-port",type=int,required=True)
    p.add_argument("--report",type=Path,required=True)
    raise SystemExit(run(p.parse_args()))
