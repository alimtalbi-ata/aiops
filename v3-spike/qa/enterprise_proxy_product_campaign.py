"""Real source LAB Core/Evidence/Twin readback, no Worker or model invocation."""
import argparse
import json
import os
from pathlib import Path
from enterprise_proxy_archive import publish, read_archive, ROOTS, require
from lab_enterprise_component_proxies import campaign, KINDS, digest
from lab_context import dynamic_context
from evidence_retrieval import index_references
from core_read import read_catalog


def checked(case, ports, token):
    core, twin, evidence = ports
    run_id = case["core_run_id"]
    a, b = dynamic_context(core, token, run_id, twin, evidence,
                           case["context_root"], include_signals=True)
    require(a["run"]["run_id"] == run_id and a["run"]["incident_id"] == case["core_incident_id"]
            and a["run"]["mode"] == "DEMO" and a["production_authorized"] is False
            and b["root"] == case["context_root"] and b["policy"] == "DENY"
            and b["production_authorized"] is False and b["rca"] == "UNKNOWN", "readback scope")
    refs = index_references(b["evidence"])
    require(len(refs) == 4 and refs == index_references(case["evidence"])
            and refs == index_references(b["verified_signals"]), "persisted reference mismatch")
    projection = read_archive([x["signal"] for x in b["verified_signals"]], b["root"])
    require(all(case[k] == v for k,v in projection.items()), "persisted projection mismatch")
    return {"core": a, "evidence": [refs[k] for k in sorted(refs)],
            "projection": projection, "affected": sorted(b["affected"], key=lambda x:x["node_id"])}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("publish","readback"))
    parser.add_argument("report", type=Path)
    parser.add_argument("core",type=int)
    parser.add_argument("twin",type=int)
    parser.add_argument("evidence",type=int)
    args = parser.parse_args()
    require(os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted",
            "disposable GitHub runner required")
    source=os.environ["GITHUB_SHA"]
    token=os.environ["V3_LAB_TOKEN"]
    ports=(args.core,args.twin,args.evidence)
    if args.mode=="publish":
        require(not args.report.exists(), "publication already attempted")
        cases=[]
        for kind in KINDS:
            for recover in (True,False):
                receipt=campaign(kind,recover=recover)
                case=publish(receipt,args.core,token,args.evidence)
                case["first_readback"]=checked(case,ports,token)
                cases.append(case)
        require(len({c["core_run_id"] for c in cases})==6 and
                len({c["core_incident_id"] for c in cases})==6 and
                len({r["evidence_id"] for c in cases for r in c["evidence"]})==24,"unique Core/Evidence identity")
        catalog=read_catalog(args.core,token)
        require({c["core_run_id"] for c in cases} <= {r["run_id"] for r in catalog["items"]},
                "catalogue missing runs")
        out={"source_sha":source,"classification":"SOURCE_LAB_PROXY_PUBLICATION_ONLY",
             "result":"PASS_SOURCE_PUBLICATION","cases":cases,"runs":6,"evidence":24,
             "production_authorized":False,"action_authorized":False,
             "worker_invoked_by_client":False,"model_invoked_by_client":False}
        args.report.write_text(json.dumps(out,sort_keys=True,indent=2)+"\n")
    else:
        original=json.loads(args.report.read_text())
        require(original["source_sha"]==source and original["result"]=="PASS_SOURCE_PUBLICATION","source binding")
        cases=original["cases"]
        require(len(cases)==6,"case inventory")
        for c in cases:
            require(checked(c,ports,token)==c["first_readback"],"readback changed after restart")
        out={"source_sha":source,"classification":"SOURCE_LAB_PROXY_READBACK_ONLY",
             "result":"PASS_SOURCE_RESTART_READBACK","runs":6,"evidence":24,
             "publication_sha256":digest(original),"production_authorized":False,
             "action_authorized":False,"worker_invoked_by_client":False,"model_invoked_by_client":False,
             "new_publications_by_client":0}
    print(json.dumps({k:v for k,v in out.items() if k!="cases"},sort_keys=True))


if __name__=="__main__":
    main()
