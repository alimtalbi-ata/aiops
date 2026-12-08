"""Real model qualification of fresh local proxy observations, no admission or action."""
import argparse
import json
import os
from pathlib import Path
import time
from enterprise_proxy_preaction import EnterprisePreactionOwner,MAX_AGE_NS
from enterprise_proxy_preaction_review import review
from lab_enterprise_component_proxies import EnterpriseProxy,KINDS,digest,require


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("report",type=Path)
    parser.add_argument("analyst",type=int)
    parser.add_argument("critic",type=int)
    args=parser.parse_args()
    require(os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted",
            "disposable runner required")
    require(not args.report.exists(),"fresh report required")
    a={"endpoint":f"http://127.0.0.1:{args.analyst}/v1/chat/completions","model":"qwen2.5:0.5b-instruct"}
    c={"endpoint":f"http://127.0.0.1:{args.critic}/v1/chat/completions","model":"qwen2.5:7b-instruct"}
    cases=[]
    def save(result):
        out={"source_sha":os.environ["GITHUB_SHA"],"classification":"FRESH_LOCAL_PROXY_REAL_MODEL_REVIEW_ONLY",
             "result":result,"freshness_ceiling_ns":MAX_AGE_NS,"cases":cases,
             "production_authorized":False,"action_authorized":False,"worker_executions":0,
             "policy_admissions":0,"persisted_evidence":False,"warmup_requests_per_model":1}
        args.report.write_text(json.dumps(out,sort_keys=True,indent=2)+"\n")
    save("INCOMPLETE")
    for kind in KINDS:
        with EnterpriseProxy(kind) as target:
            owner=EnterprisePreactionOwner(target)
            target.inject()
            receipt=owner.observe()
            deadline=owner.admission_deadline(receipt)
            start=time.monotonic_ns()
            item={"incident_type":kind,"target_id":target.target_id,"observation":receipt}
            try:
                bundle=review(owner,receipt,a,c)
                # The review must return while the original fault is still fresh.
                owner.read_for_review(receipt)
                remaining=deadline-time.monotonic_ns()
                require(remaining>0,"expired before campaign readback")
                out=bundle["review"]
                require(out["review_sha256"]==digest({k:v for k,v in out.items() if k!="review_sha256"})
                        and out["action_authorized"] is False and out["production_authorized"] is False,
                        "review integrity")
                item.update(bundle=bundle,remaining_ns=remaining,
                            result="SUPPORTED" if out["state"]=="OBSERVATION_SUPPORTED" and
                            len(out["invocations"])==2 and all(x["status"]=="VALIDATED" for x in out["invocations"])
                            else "ABSTAINED_OR_UNVALIDATED")
            except ValueError:
                item.update(result="REFUSED",remaining_ns=max(0,deadline-time.monotonic_ns()))
            item["elapsed_ns"]=time.monotonic_ns()-start
            item["target_still_faulted"]=target.state=="FAULT"
            require(item["target_still_faulted"],"unexpected target action")
            cases.append(item)
            save("INCOMPLETE")
    full=len(cases)==3 and all(c["result"]=="SUPPORTED" for c in cases)
    save("PASS_FRESH_DUAL_MODEL_REVIEW" if full else "INCOMPLETE_FRESH_DUAL_MODEL_REVIEW")
    print(json.dumps({"cases":[{"kind":c["incident_type"],"result":c["result"],"remaining_ns":c["remaining_ns"]} for c in cases],
                      "full":full,"production_authorized":False},sort_keys=True))
    require(full,"fresh dual-model qualification incomplete")


if __name__=="__main__":
    main()
