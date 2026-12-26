"""Real DGX inference over synthetic E25 history only; no production authority."""
import json,tempfile,time
from ai_runtime import provider_pair
from dual_model_advisory import DGX_ENDPOINT,DGX_MODEL
from ai_invocation_ledger import InvocationLedger
from enterprise_context import digest
from poc_real_rag import seed,qualify

def main():
    report={"classification":"DGX_SYNTHETIC_RAG_QUALIFICATION","result":"FAIL",
            "model":DGX_MODEL,"model_independence_attested":False,
            "production_authorized":False,"operational_decision":"DENY"}
    try:
        provider={"endpoint":DGX_ENDPOINT,"model":DGX_MODEL}
        providers=provider_pair(dict(analyst=provider,critic=provider))
        with tempfile.TemporaryDirectory(prefix="aiops-dgx-") as root:
            ledger=InvocationLedger(root)
            history,context=seed(ledger)
            start=time.monotonic()
            result=ledger.execute_rag(history,*providers,timeout_seconds=120)
            out=result["assessment"]
            stored=InvocationLedger(root).read(result["review_id"])
            report.update(quality=qualify(out,context),state=out["state"],
                wall_ms=round((time.monotonic()-start)*1000,3),
                invocations=out["invocations"],review_id=result["review_id"],
                receipt_sha256=result["receipt_sha256"],
                ledger_match=stored["receipt_sha256"]==result["receipt_sha256"]
                    and stored["record"]["invocations"]==out["invocations"]
                    and stored["record"]["context_sha256"]==digest(context))
            if report["quality"]["pass"] and report["ledger_match"]:
                report["result"]="PASS"
    except Exception as exc:
        report["error_class"]=type(exc).__name__
    print(json.dumps(report,indent=2,sort_keys=True))
    return 0 if report["result"]=="PASS" else 1

if __name__=="__main__":
    raise SystemExit(main())
