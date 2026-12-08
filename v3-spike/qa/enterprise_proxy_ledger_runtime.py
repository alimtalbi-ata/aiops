"""Real LAB model reviews persisted through the existing EnterpriseClock ledger.

Replay is a separate process, with no model configuration and model containers stopped.
Completed receipts only; no exactly-once claim for interrupted inference.
"""
import argparse
from contextlib import closing
import json
import os
from pathlib import Path
from ai_invocation_ledger import InvocationLedger
from enterprise_proxy_archive import require
from enterprise_proxy_product_campaign import checked
from lab_context import dynamic_context
from lab_enterprise_component_proxies import digest


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("mode",choices=("execute","readback"))
    parser.add_argument("publication",type=Path)
    parser.add_argument("report",type=Path)
    parser.add_argument("ledger_root",type=Path)
    for name in ("core","twin","evidence"):
        parser.add_argument(name,type=int)
    parser.add_argument("--analyst",type=int)
    parser.add_argument("--critic",type=int)
    args=parser.parse_args()
    require(os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted","disposable runner")
    source=os.environ["GITHUB_SHA"]
    token=os.environ["V3_LAB_TOKEN"]
    original=json.loads(args.publication.read_text())
    cases=original["cases"]
    require(original["source_sha"]==source and original["result"]=="PASS_SOURCE_PUBLICATION"
            and len(cases)==6 and len({c["core_run_id"] for c in cases})==6,"source publication required")
    ports=(args.core,args.twin,args.evidence)
    def reader_for(case):
        def reader(rid):
            require(rid==case["core_run_id"],"foreign run")
            return dynamic_context(args.core,token,rid,args.twin,args.evidence,case["context_root"],include_signals=True)
        return reader
    def verify(case,receipt):
        out=receipt["assessment"]
        require(receipt["receipt_persisted"] is True and out["run_id"]==case["core_run_id"]
                and out["root_cause"]=="UNKNOWN" and out["production_authorized"] is False
                and out["action_authorized"] is False and out["learn_eligible"] is False,
                "review authority")
        require(checked(case,ports,token)==case["first_readback"],"review changed archive")
    if args.mode=="execute":
        require(type(args.analyst) is int and type(args.critic) is int and not args.report.exists()
                and not (args.ledger_root/"enterprise-e2").exists(),"fresh execution required")
        args.ledger_root.mkdir(mode=0o700)
        ledger=InvocationLedger(args.ledger_root)
        a={"endpoint":f"http://127.0.0.1:{args.analyst}/v1/chat/completions","model":"qwen2.5:0.5b-instruct"}
        c={"endpoint":f"http://127.0.0.1:{args.critic}/v1/chat/completions","model":"qwen2.5:7b-instruct"}
        receipts=[]
        def save(result):
            report={"source_sha":source,"classification":"SOURCE_LAB_PROXY_LEDGER_EXECUTION_ONLY",
                    "publication_sha256":digest(original),"result":result,"receipts":receipts,
                    "production_authorized":False,"action_authorized":False}
            args.report.write_text(json.dumps(report,sort_keys=True,indent=2)+"\n")
        save("INCOMPLETE")
        for case in cases:
            reader=reader_for(case)
            receipt=ledger.execute_enterprise_proxy(reader,case["core_run_id"],a,c)
            verify(case,receipt)
            receipts.append(receipt)
            save("INCOMPLETE")
        calls=[x for r in receipts for x in r["assessment"]["invocations"]]
        full=all(len(r["assessment"]["invocations"])==2 and all(x["status"]=="VALIDATED" for x in r["assessment"]["invocations"]) for r in receipts)
        require(len({r["review_id"] for r in receipts})==6,"review identity")
        save("PASS_FULL_LEDGER_DUAL_MODEL_REVIEW" if full else "INCOMPLETE_DUAL_MODEL_REVIEW")
        print(json.dumps({"reviews":len(receipts),"calls":len(calls),"validated":sum(x["status"]=="VALIDATED" for x in calls),
                          "full_dual_model_review":full,"states":[r["assessment"]["state"] for r in receipts]},sort_keys=True))
        # Do not stop before the readback phase: preserve truthful incomplete model outcomes.
    else:
        require(args.analyst is None and args.critic is None and args.report.exists(),"provider-free readback required")
        report=json.loads(args.report.read_text())
        require(report["source_sha"]==source and report["publication_sha256"]==digest(original)
                and len(report["receipts"])==6,"complete receipt inventory")
        dbpath=args.ledger_root/"enterprise-e2"/"world.sqlite3"
        require(dbpath.is_file(),"existing ledger required")
        ledger=InvocationLedger(args.ledger_root)
        with closing(ledger.clock.connect()) as db:
            require(db.execute("SELECT COUNT(*) FROM ai_enterprise_proxy_reviews").fetchone()[0]==6,"ledger count")
        for case,receipt in zip(cases,report["receipts"]):
            observed=ledger.read_enterprise_proxy(receipt["review_id"],reader_for(case),case["core_run_id"])
            require(observed==receipt,"ledger readback changed")
            verify(case,observed)
        out={"source_sha":source,"classification":"SOURCE_LAB_PROXY_LEDGER_READBACK_ONLY",
             "result":"PASS_LEDGER_READBACK","reviews":6,"runs":6,"evidence":24,
             "execution_report_sha256":digest(report),"new_model_invocations_by_client":0,
             "new_publications_by_client":0,"production_authorized":False,
             "full_dual_model_review":report["result"]=="PASS_FULL_LEDGER_DUAL_MODEL_REVIEW"}
        print(json.dumps(out,sort_keys=True))


if __name__=="__main__":
    main()
