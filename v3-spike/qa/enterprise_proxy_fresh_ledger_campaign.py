"""Real fresh reviews through durable product ledger and provider-free replay."""
import argparse
import json
import os
from pathlib import Path
import time
from enterprise_proxy_preaction import EnterprisePreactionOwner,MAX_AGE_NS
from contextlib import closing
from ai_invocation_ledger import InvocationLedger,digest as ledger_digest
from enterprise_clock import EnterpriseClock
from enterprise_proxy_archive import ROOTS
from lab_enterprise_component_proxies import EnterpriseProxy,KINDS,digest,require
from lab_context import dynamic_context
from core_read import read_catalog


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("mode",choices=("publish","readback"))
    parser.add_argument("report",type=Path)
    parser.add_argument("ledger_root",type=Path)
    for name in ("core","twin","evidence"):
        parser.add_argument(name,type=int)
    parser.add_argument("--analyst",type=int)
    parser.add_argument("--critic",type=int)
    args=parser.parse_args()
    require(os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted","disposable runner required")
    token=os.environ["V3_LAB_TOKEN"]
    source=os.environ["GITHUB_SHA"]
    def reader(kind):
        def load(rid):
            return dynamic_context(args.core,token,rid,args.twin,args.evidence,ROOTS[kind],include_signals=True)
        return load
    def inventory(cases,clock):
        bindings=[c["binding"] for c in cases]
        require(len(bindings)==3 and {c["incident_type"] for c in cases}==set(KINDS)
                and len({b["run_id"] for b in bindings})==3 and len({b["incident_id"] for b in bindings})==3
                and len({b["target_id"] for b in bindings})==3,"distinct cases")
        ids=[e["evidence_id"] for b in bindings for e in [b["metadata"],*b["bindings"].values()]]
        require(len(ids)==12 and len(set(ids))==12,"distinct Evidence")
        receipts=[c["receipt"] for c in cases]
        require(len({r["review_id"] for r in receipts})==3,"distinct reviews")
        with closing(clock.connect()) as db:
            db.execute("PRAGMA query_only=ON")
            attempts=dict(db.execute("SELECT target_id,observation_sha256 FROM ai_enterprise_preaction_attempts"))
            rows=db.execute("SELECT review_id,run_id,target_id,payload,payload_hash FROM ai_enterprise_preaction_reviews").fetchall()
        require(attempts=={b["target_id"]:b["observation_sha256"] for b in bindings} and len(rows)==3,"durable inventory")
        expected={r["review_id"]:r for r in receipts}
        for rid,run,target,raw,sha in rows:
            record=json.loads(raw);r=expected[rid]
            require(ledger_digest(record)==sha==r["receipt_sha256"] and record["binding"]==r["binding"] and record["bundle"]["review"]==r["assessment"] and run==r["binding"]["run_id"] and target==r["binding"]["target_id"],"complete ledger record")
        catalog=read_catalog(args.core,token)
        require({b["run_id"] for b in bindings}<={i["run_id"] for i in catalog["items"]},"catalogue scope")
    if args.mode=="publish":
        require(type(args.analyst) is int and type(args.critic) is int and not args.report.exists(),"fresh publication required")
        require(not args.ledger_root.exists(),"fresh ledger required")
        args.ledger_root.mkdir(mode=0o700)
        ledger=InvocationLedger(args.ledger_root)
        a={"endpoint":f"http://127.0.0.1:{args.analyst}/v1/chat/completions","model":"qwen2.5:0.5b-instruct"}
        c={"endpoint":f"http://127.0.0.1:{args.critic}/v1/chat/completions","model":"qwen2.5:7b-instruct"}
        cases=[]
        def save(result):
            out={"source_sha":source,"classification":"SOURCE_LAB_FRESH_PROXY_LEDGER_ONLY",
                 "result":result,"cases":cases,"freshness_ceiling_ns":MAX_AGE_NS,
                 "production_authorized":False,"action_authorized":False,"worker_executions_by_client":0,
                 "policy_admissions_by_client":0,"full_review_in_product_ledger":True}
            args.report.write_text(json.dumps(out,sort_keys=True,indent=2)+"\n")
        save("INCOMPLETE")
        for kind in KINDS:
            with EnterpriseProxy(kind) as target:
                owner=EnterprisePreactionOwner(target)
                target.inject()
                receipt=owner.observe()
                deadline=owner.admission_deadline(receipt)
                item={"incident_type":kind,"observation":receipt}
                cases.append(item)
                save("INCOMPLETE")
                saved=ledger.execute_enterprise_preaction(owner,receipt,args.core,token,args.evidence,reader(kind),a,c)
                require(saved["receipt_persisted"] is True,"ledger receipt required")
                item["receipt"]=saved
                binding=saved["binding"]
                item["binding"]=binding
                item["remaining_after_ledger_ns"]=max(0,deadline-time.monotonic_ns())
                item["target_still_faulted"]=target.state=="FAULT"
                require(item["target_still_faulted"] and binding["action_authorized"] is False
                        and binding["live_freshness_attested"] is False,"publication authority")
                save("INCOMPLETE")
        inventory(cases,ledger.clock)
        full=all(x["receipt"]["assessment"]["state"]=="OBSERVATION_SUPPORTED"
                 and len(x["receipt"]["assessment"]["invocations"])==2
                 and all(i["status"]=="VALIDATED" for i in x["receipt"]["assessment"]["invocations"]) for x in cases)
        save("PASS_FRESH_LEDGER_PUBLICATION" if full else "INCOMPLETE_DUAL_MODEL_REVIEW")
        print(json.dumps({"runs":3,"evidence":12,"ledger_reviews":3,"full_dual_model_review":full,
                          "remaining_after_ledger_ns":[x["remaining_after_ledger_ns"] for x in cases]},sort_keys=True))
    else:
        require(args.analyst is None and args.critic is None,"provider-free replay required")
        report=json.loads(args.report.read_text())
        require(report["source_sha"]==source and len(report["cases"])==3,"source report identity")
        require((args.ledger_root/"enterprise-e2"/"world.sqlite3").is_file(),"existing ledger required")
        clock=EnterpriseClock(args.ledger_root)
        cases=report["cases"];inventory(cases,clock)
        for case in cases:
            b=case["binding"]
            saved=case["receipt"]
            observed=InvocationLedger.enterprise_preaction_snapshot(clock,reader(case["incident_type"]),b["run_id"],saved["review_id"])
            require(observed=={"classification":"SYNTHETIC_GAMMA_ENTERPRISE_PREACTION_READBACK","inference_performed":False,**saved},"ledger changed after restart")
        print(json.dumps({"source_sha":source,"result":"PASS_FRESH_LEDGER_REPLAY",
              "runs":3,"evidence":12,"publication_sha256":digest(report),
              "full_dual_model_review":report["result"]=="PASS_FRESH_LEDGER_PUBLICATION",
              "new_model_invocations_by_client":0,"new_publications_by_client":0,
              "production_authorized":False,"live_freshness_attested":False},sort_keys=True))


if __name__=="__main__":
    main()
