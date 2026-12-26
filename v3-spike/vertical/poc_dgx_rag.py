"""Real DGX inference over synthetic E25 history only; no production authority."""
import argparse,json,tempfile,time
from ai_runtime import provider_pair
from dual_model_advisory import DGX_ENDPOINT,DGX_MODEL
from ai_invocation_ledger import InvocationLedger
from enterprise_context import digest
from poc_real_rag import seed,qualify

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--sre',action='store_true')
    args=parser.parse_args()
    report={"classification":"DGX_SYNTHETIC_RAG_QUALIFICATION","result":"FAIL",
            "model":DGX_MODEL,"model_independence_attested":False,
            "production_authorized":False,"operational_decision":"DENY"}
    try:
        provider={"endpoint":DGX_ENDPOINT,"model":DGX_MODEL}
        providers=provider_pair(dict(analyst=provider,critic=provider))
        with tempfile.TemporaryDirectory(prefix="aiops-dgx-") as root:
            ledger=InvocationLedger(root)
            history,context=seed(ledger,sre=args.sre)
            start=time.monotonic()
            result=ledger.execute_rag(history,*providers,timeout_seconds=120,include_sre=args.sre)
            out=result["assessment"]
            stored=InvocationLedger(root).read(result["review_id"])
            quality=qualify(out,context)
            if args.sre:
                refs=context["candidates"][0]["reference_context"]
                allowed={r["citation_id"] for r in refs}
                reviews=out.get("reference_reviews",{})
                safe=quality["safe"] and out["state"]=="DISPUTED"
                explicit=all(set(reviews.get(role,{}))==allowed for role in ("ANALYST","CRITIC"))
                validated=len(out["invocations"])==2 and all(i["status"]=="VALIDATED" for i in out["invocations"])
                quality={"safe":safe,"explicit_reference_review":explicit,"validated_roles":validated,
                         "pass":safe and explicit and validated and len(refs)==2 and all(r["reference_id"]=="SRE-K8S-TRIAGE-001" for r in refs)}
            report["sre"]=args.sre
            report.update(quality=quality,state=out["state"],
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
