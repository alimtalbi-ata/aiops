"""One real model pair on a fresh deterministic Storage fixture; no installed Run."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import tempfile
from ai_runtime import AdvisoryRuntime
from ai_invocation_ledger import InvocationLedger
from model_attestation import SPECS,IMAGE,attest
from enterprise_context import Graph,P
from storage_p2_twin_context import graph_digest
from test_storage_historical_twin import graph_fixture

BRANCH="archive/v3-po-storage-native-core-20261212"
ROOT=Path(__file__).resolve().parents[2]
JS=ROOT/"v3-spike/kit/san-sim/storage-p2-model-fixture.mjs"

def require(ok):
    if not ok:
        raise ValueError("unverified_storage_model_fixture")

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--report",type=Path,required=True)
    args=parser.parse_args()
    require(os.getenv("GITHUB_ACTIONS")=="true" and os.getenv("RUNNER_ENVIRONMENT")=="github-hosted"
            and os.getenv("GITHUB_REPOSITORY")=="alimtalbi-ata/aiops" and os.getenv("GITHUB_REF_NAME")==BRANCH
            and os.getenv("GITHUB_RUN_ATTEMPT")=="1"
            and subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip()==os.getenv("GITHUB_SHA"))
    report={"classification":"V3_STORAGE_P2_REAL_MODEL_FIXTURE_ONLY","result":"FAIL","source_sha":os.getenv("GITHUB_SHA"),
            "image":IMAGE,"models":[],"assessment":None,"core_service_exercised":False,
            "evidence_service_exercised":False,"twin_service_exercised":False,"fixture_identities_only":True,
            "production_authorized":False,"action_authorized":False}
    def save():
        args.report.parent.mkdir(parents=True,exist_ok=True)
        args.report.write_text(json.dumps(report,indent=2,sort_keys=True)+"\n")
    save()
    ports=(18134,18135)
    try:
        report["models"]=[attest(port,*spec) for port,spec in zip(ports,SPECS)]
        providers={role:{"endpoint":f"http://127.0.0.1:{port}/v1/chat/completions","model":spec[0]}
                   for role,port,spec in zip(("analyst","critic"),ports,SPECS)}
        raw=graph_fixture()
        stamp=datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00","Z")
        def load():
            data=subprocess.check_output(["node",str(JS),stamp],cwd=ROOT,timeout=5)
            require(len(data)<=65536)
            r=json.loads(data)
            b={"classification":"RELATED_LAB_STORAGE_CONTEXT_NOT_ASSET_EQUIVALENCE",
               "storage_binding":r["storage_binding"],"evidence_ref":r["evidence_ref"],
               "reference_root":P+"STORAGE-PAR","topology_sha256":graph_digest(Graph(raw))}
            return r,b,raw
        with tempfile.TemporaryDirectory() as root:
            ledger=InvocationLedger(root)
            runtime=AdvisoryRuntime(ledger.clock,providers)
            out=runtime.execute_storage(load)
        report["assessment"]=out
        report["model_digests_unchanged"]=[attest(port,*spec) for port,spec in zip(ports,SPECS)]==report["models"]
        calls=out["invocations"]
        # A valid Critic challenge is a successful guarded review, not a
        # successful diagnosis. Preserve DISPUTED and never rerun to force agreement.
        decision=(out.get("state"),out.get("reason"),
                  (out.get("critic") or {}).get("verdict"))
        if (decision in (("MODELED_ALERT_REVIEWED","RPO_THRESHOLD_COMPATIBILITY_ONLY","AGREE_CANDIDATE"),
                         ("DISPUTED","MODEL_CHALLENGE","CHALLENGE_CANDIDATE"))
            and (out.get("analyst") or {}).get("verdict")=="SELECT_CANDIDATE"
            and out.get("analyst",{}).get("candidate_id")==out.get("critic",{}).get("candidate_id")=="C001"
            and out.get("analyst",{}).get("evidence_ids")==out.get("critic",{}).get("evidence_ids")==["O001"]
            and [x.get("role") for x in calls]==["ANALYST","CRITIC"]
            and out.get("operational_decision")=="DENY"
            and all(out.get(k) is False for k in ("causality_established","physical_io_verified"))
            and len(calls)==2
            and all(x["status"]=="VALIDATED" and x["usage_source"]=="provider_reported" and x["total_tokens"]>0 for x in calls)
            and out["root_cause"]=="UNKNOWN" and out["receipt_persisted"] is False
            and out["action_authorized"] is False and out["production_authorized"] is False
            and report["model_digests_unchanged"]):
            report["result"]="PASS"
    except Exception as exc:
        report["error_class"]=type(exc).__name__
    finally:
        save()
        print(json.dumps(report,sort_keys=True))
    return 0 if report["result"]=="PASS" else 1

if __name__=="__main__":
    raise SystemExit(main())
