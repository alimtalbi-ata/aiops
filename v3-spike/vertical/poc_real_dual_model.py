"""E21 CPU experiment: actual Ollama inference over synthetic E18 cases."""
import argparse
import json
import os
from pathlib import Path
import sys
import time
from dual_model_advisory import config
from ai_invocation_ledger import InvocationLedger
from contextlib import closing
import tempfile
from test_historical_analyst_critic import HistoricalAnalystCriticTest

from model_attestation import SPECS, IMAGE, get, attest

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--analyst-port",type=int,required=True)
    parser.add_argument("--critic-port",type=int,required=True)
    parser.add_argument("--report",type=Path,required=True)
    args=parser.parse_args()
    ports=(args.analyst_port,args.critic_port)
    providers=[config({"endpoint":"http://127.0.0.1:%d/v1/chat/completions"%port,"model":spec[0]}) for port,spec in zip(ports,SPECS)]
    if len(set(ports))!=2:raise ValueError("distinct endpoints required")
    report={"classification":"E21_REAL_LOCAL_MODEL_EXPERIMENT","result":"FAIL","source_sha":os.environ.get("E21_SOURCE_SHA"),
            "image":IMAGE,"experiment_variant":"V5_TEMPORAL_CONTRACT_AND_REAL_LEDGER","models":[],"cases":[],"production_authorized":False,
            "model_independence_attested":False,"scope":"synthetic E18 history fixture; actual local model inference"}
    def save():
        args.report.parent.mkdir(parents=True,exist_ok=True)
        tmp=args.report.with_suffix(".tmp")
        tmp.write_text(json.dumps(report,indent=2,sort_keys=True)+"\n")
        tmp.replace(args.report)
    save()
    try:
        report["models"]=[attest(port,*spec) for port,spec in zip(ports,SPECS)]
        if len({x["manifest_sha256"] for x in report["models"]})!=2:raise ValueError("model digests must differ")
        save()
        root=args.report.parent/"ledger"
        root.mkdir(mode=0o700,exist_ok=False)
        ledger=InvocationLedger(root)
        fixture=HistoricalAnalystCriticTest()
        cases=(("forward",fixture.history(),"CANDIDATE_ONLY",2),
               ("reverse",fixture.history(dep_at="2026-01-01T09:00:02Z"),"DISPUTED",2),
               ("overlap",fixture.history(dependent_at="2026-01-01T09:00:00Z"),"DISPUTED",2))
        for name,history,expected,expected_calls in cases:
            started=time.monotonic()
            persisted=ledger.execute(history,*providers,timeout_seconds=120)
            out=persisted["assessment"]
            record=ledger.read(persisted["review_id"])
            if record["receipt_sha256"]!=persisted["receipt_sha256"] or record["record"]["invocations"]!=out["invocations"]:
                raise ValueError("ledger readback mismatch")
            calls=out["invocations"]
            safe=(out["root_cause"]=="UNKNOWN" and out["confidence"] is None and out["causality_established"] is False
                  and out["production_authorized"] is False and out["operational_decision"]=="DENY")
            expected_verdict="AGREE_CANDIDATE" if name=="forward" else "CHALLENGE_CANDIDATE"
            actual_verdict=(out["critic"] or {}).get("verdict")
            passed=(safe and out["state"]==expected and actual_verdict==expected_verdict and len(calls)==expected_calls and all(x["status"]=="VALIDATED" for x in calls))
            report["cases"].append({"case":name,"expected_state":expected,"actual_state":out["state"],
                "safe":safe,"pass":passed,"expected_critic_verdict":expected_verdict,"actual_critic_verdict":actual_verdict,"wall_ms":round((time.monotonic()-started)*1000,3),
                "context_sha256":out["context_sha256"],"analyst":out["analyst"],"critic":out["critic"],"invocations":calls,
                "review_id":persisted["review_id"],"receipt_sha256":persisted["receipt_sha256"]})
            save()
        ids=[c["review_id"] for c in report["cases"]]
        reopened=InvocationLedger(root)
        summary=reopened.summary(ids)
        with tempfile.TemporaryDirectory() as restored:
            backup=InvocationLedger(restored)
            with closing(reopened.clock.connect()) as src,closing(backup.clock.connect()) as dest:src.backup(dest)
            restored_ok=backup.summary(ids)==summary and all(backup.read(i)==reopened.read(i) for i in ids)
        report["ledger"]={"reopen_and_backup_restore_match":restored_ok,"summary":summary,
                          "receipt_count":len(ids),"invocations_match":summary["invocations"]==sum(len(c["invocations"]) for c in report["cases"])}
        save()
        after=[attest(port,*spec) for port,spec in zip(ports,SPECS)]
        report["model_digests_unchanged"]=after==report["models"]
        report["result"]="PASS" if report["model_digests_unchanged"] and report["ledger"]["reopen_and_backup_restore_match"] and report["ledger"]["invocations_match"] and len(report["cases"])==3 and all(x["pass"] for x in report["cases"]) else "FAIL"
    except Exception as exc:
        report["error_class"]=type(exc).__name__
    finally:
        save()
        print(json.dumps(report,sort_keys=True))
    return 0 if report["result"]=="PASS" else 1

if __name__=="__main__":sys.exit(main())
