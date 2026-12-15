"""Real fresh local reviews, Core/Evidence publication and provider-free replay.

The campaign receipt retains the full review bundle; Core persists its bounded
projection. The JSON is qualification evidence, not the product AI ledger.
No action, admission or cross-store atomicity claim.
"""
import argparse
import json
import os
from pathlib import Path
import time
from enterprise_proxy_preaction import EnterprisePreactionOwner,MAX_AGE_NS
from enterprise_proxy_preaction_review import review
from enterprise_proxy_preaction_binding import publish,bind_readback
from enterprise_proxy_archive import ROOTS
from lab_enterprise_component_proxies import EnterpriseProxy,KINDS,digest,require
from lab_context import dynamic_context
from core_read import read_catalog


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("mode",choices=("publish","readback"))
    parser.add_argument("report",type=Path)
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
    def inventory(cases):
        bindings=[c["binding"] for c in cases]
        require(len(bindings)==3 and {c["incident_type"] for c in cases}==set(KINDS)
                and len({b["run_id"] for b in bindings})==3 and len({b["incident_id"] for b in bindings})==3
                and len({b["target_id"] for b in bindings})==3,"distinct cases")
        ids=[e["evidence_id"] for b in bindings for e in [b["metadata"],*b["bindings"].values()]]
        require(len(ids)==12 and len(set(ids))==12,"distinct Evidence")
        catalog=read_catalog(args.core,token)
        require({b["run_id"] for b in bindings}<={i["run_id"] for i in catalog["items"]},"catalogue scope")
    if args.mode=="publish":
        require(type(args.analyst) is int and type(args.critic) is int and not args.report.exists(),"fresh publication required")
        a={"endpoint":f"http://127.0.0.1:{args.analyst}/v1/chat/completions","model":"qwen2.5:0.5b-instruct"}
        c={"endpoint":f"http://127.0.0.1:{args.critic}/v1/chat/completions","model":"qwen2.5:7b-instruct"}
        cases=[]
        def save(result):
            out={"source_sha":source,"classification":"SOURCE_LAB_FRESH_PROXY_PUBLICATION_ONLY",
                 "result":result,"cases":cases,"freshness_ceiling_ns":MAX_AGE_NS,
                 "production_authorized":False,"action_authorized":False,"worker_executions_by_client":0,
                 "policy_admissions_by_client":0,"full_review_in_product_ledger":False}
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
                bundle=review(owner,receipt,a,c)
                item["bundle"]=bundle
                item["remaining_before_publication_ns"]=deadline-time.monotonic_ns()
                save("INCOMPLETE")
                require(item["remaining_before_publication_ns"]>0,"expired before publication")
                binding=publish(owner,receipt,bundle,args.core,token,args.evidence,reader(kind))
                item["binding"]=binding
                item["remaining_after_publication_ns"]=max(0,deadline-time.monotonic_ns())
                item["target_still_faulted"]=target.state=="FAULT"
                require(item["target_still_faulted"] and binding["action_authorized"] is False
                        and binding["live_freshness_attested"] is False,"publication authority")
                save("INCOMPLETE")
        inventory(cases)
        full=all(x["bundle"]["review"]["state"]=="OBSERVATION_SUPPORTED"
                 and len(x["bundle"]["review"]["invocations"])==2
                 and all(i["status"]=="VALIDATED" for i in x["bundle"]["review"]["invocations"]) for x in cases)
        save("PASS_FRESH_SOURCE_PUBLICATION" if full else "INCOMPLETE_DUAL_MODEL_REVIEW")
        print(json.dumps({"runs":3,"evidence":12,"full_dual_model_review":full,
                          "remaining_after_publication_ns":[x["remaining_after_publication_ns"] for x in cases]},sort_keys=True))
    else:
        require(args.analyst is None and args.critic is None,"provider-free replay required")
        report=json.loads(args.report.read_text())
        require(report["source_sha"]==source and len(report["cases"])==3,"source report identity")
        cases=report["cases"];inventory(cases)
        for case in cases:
            b=case["binding"]
            observed=bind_readback(reader(case["incident_type"]),b["run_id"],case["observation"],case["bundle"])
            require(observed==b,"binding changed after restart")
        print(json.dumps({"source_sha":source,"result":"PASS_FRESH_SOURCE_REPLAY",
              "runs":3,"evidence":12,"publication_sha256":digest(report),
              "full_dual_model_review":report["result"]=="PASS_FRESH_SOURCE_PUBLICATION",
              "new_model_invocations_by_client":0,"new_publications_by_client":0,
              "production_authorized":False,"live_freshness_attested":False},sort_keys=True))


if __name__=="__main__":
    main()
