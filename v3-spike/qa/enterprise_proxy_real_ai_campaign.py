"""Real model review of six previously published source LAB archives."""
import argparse
import json
import os
from pathlib import Path
from enterprise_proxy_ai_review import review
from enterprise_proxy_archive import require
from enterprise_proxy_product_campaign import checked
from lab_context import dynamic_context
from lab_enterprise_component_proxies import digest


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("publication",type=Path)
    parser.add_argument("report",type=Path)
    for name in ("core","twin","evidence","analyst","critic"):
        parser.add_argument(name,type=int)
    args=parser.parse_args()
    require(os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted","disposable runner")
    source=os.environ["GITHUB_SHA"]
    token=os.environ["V3_LAB_TOKEN"]
    original=json.loads(args.publication.read_text())
    require(original["source_sha"]==source and original["result"]=="PASS_SOURCE_PUBLICATION"
            and len(original["cases"])==6 and not args.report.exists(),"source publication required")
    a={"endpoint":f"http://127.0.0.1:{args.analyst}/v1/chat/completions","model":"qwen2.5:0.5b-instruct"}
    c={"endpoint":f"http://127.0.0.1:{args.critic}/v1/chat/completions","model":"qwen2.5:7b-instruct"}
    results=[]
    def save(result):
        out={"source_sha":source,"classification":"SOURCE_LAB_PROXY_REAL_MODEL_REVIEW_ONLY",
             "result":result,"publication_sha256":digest(original),"reviews":results,
             "production_authorized":False,"action_authorized":False,"worker_invoked_by_client":False,
             "new_publications_by_client":0}
        args.report.write_text(json.dumps(out,sort_keys=True,indent=2)+"\n")
        return out
    save("INCOMPLETE")
    for case in original["cases"]:
        ports=(args.core,args.twin,args.evidence)
        require(checked(case,ports,token)==case["first_readback"],"publication changed")
        def reader(rid):
            require(rid==case["core_run_id"],"foreign run")
            return dynamic_context(args.core,token,rid,args.twin,args.evidence,
                                   case["context_root"],include_signals=True)
        result=review(reader,case["core_run_id"],a,c)
        require(result["root_cause"]=="UNKNOWN" and result["production_authorized"] is False
                and result["action_authorized"] is False and result["learn_eligible"] is False,
                "review authority")
        require(checked(case,ports,token)==case["first_readback"],"review changed archive")
        results.append(result)
        save("INCOMPLETE")
    calls=[x for r in results for x in r["invocations"]]
    require(len(results)==6 and len({r["run_id"] for r in results})==6,"case inventory")
    # Abstention is a valid model result. Never fill in missing or rejected output.
    validated=sum(x["status"]=="VALIDATED" for x in calls)
    full=all(len(r["invocations"])==2 and all(x["status"]=="VALIDATED" for x in r["invocations"]) for r in results)
    out=save("PASS_FULL_DUAL_MODEL_REVIEW" if full else "INCOMPLETE_DUAL_MODEL_REVIEW")
    print(json.dumps({"result":out["result"],"reviews":len(results),"calls":len(calls),
                      "validated":validated,"states":[r["state"] for r in results]},sort_keys=True))
    require(full,"full dual model review not established")


if __name__=="__main__":
    main()
