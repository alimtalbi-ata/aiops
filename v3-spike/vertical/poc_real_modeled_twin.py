"""Real pinned local models on modeled Twin data, not a measured incident or RCA."""
import argparse,json,os,sys,tempfile
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
from ai_invocation_ledger import InvocationLedger
from ai_runtime import provider_pair
from enterprise_context import digest
from enterprise_parametric import DATACENTER_PROFILE
from enterprise_observation_correlation import modeled_review_context
from model_attestation import SPECS,IMAGE,attest
from test_enterprise_datacenter_scenarios import graph

def publish_fixture(rows):
    # Existing E2 clock needs a publication adapter. This is not Core/Evidence.
    key=digest(rows)
    return {"production_authorized":False,"core":{"run":{"mode":"DEMO","run_id":"RUN-"+key[:16].upper(),
            "incident_id":"INC-CI-INGEST-"+key[16:48]}},
            "stored_evidence":[{"evidence_id":f"E30-{key[:16]}-{i}","payload_hash":digest(row)} for i,row in enumerate(rows)]}

def select_windows(clock,g):
    cfg={"seed":42,"horizon":64,"frequency_pct":40,"min_duration":1,"max_duration":2,
         "max_users":5,"catalog_profile":DATACENTER_PROFILE}
    clock.configure_parametric(cfg,g)
    for tick in range(1,65):clock.advance(tick,publish_fixture)
    # Choose windows by observed numeric crossings only. No private plan labels.
    possible={}
    nominal=None
    for tick in range(1,65):
        p=clock.parametric_correlation(g,through_tick=tick)
        _,candidates,_=modeled_review_context(p)
        if not candidates and nominal is None:nominal=p
        if len(candidates)==1:
            c=next(iter(candidates.values()))
            kind=g.nodes[c["resource"]]["type"]
            possible.setdefault(kind,p)
    priority=("esxi_host","nova_compute","virtual_network","san_path","nas_share","object_pool",
              "load_balancer","firewall","network","storage","identity","database","compute")
    chosen=[(k,possible[k]) for k in priority if k in possible][:3]
    if len(chosen)!=3 or nominal is None or chosen[0][0] not in priority[:8]:
        raise ValueError("insufficient diverse modeled windows")
    return chosen,nominal

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--analyst-port",type=int,required=True)
    parser.add_argument("--critic-port",type=int,required=True)
    parser.add_argument("--report",type=Path,required=True)
    args=parser.parse_args()
    ports=(args.analyst_port,args.critic_port)
    providers=provider_pair(dict(zip(("analyst","critic"),[
        {"endpoint":f"http://127.0.0.1:{port}/v1/chat/completions","model":spec[0]} for port,spec in zip(ports,SPECS)])))
    report={"classification":"E30_REAL_MODELED_TWIN_REVIEW","result":"FAIL","source_sha":os.environ.get("GITHUB_SHA"),
        "image":IMAGE,"cases":[],"production_authorized":False,"operational_decision":"DENY",
        "scope":"Actual local pinned model inference; modeled observations and fixture publication; no measured RCA or vendor action"}
    def save():
        args.report.parent.mkdir(parents=True,exist_ok=True)
        tmp=args.report.with_suffix(".tmp")
        tmp.write_text(json.dumps(report,indent=2,sort_keys=True)+"\n")
        tmp.replace(args.report)
    save()
    try:
        report["models"]=[attest(port,*spec) for port,spec in zip(ports,SPECS)]
        save()
        g=graph()
        with tempfile.TemporaryDirectory() as root:
            ledger=InvocationLedger(root)
            chosen,nominal=select_windows(ledger.clock,g)
            all_receipts=[]
            def load(**window):return ledger.clock.parametric_correlation(g,**window)
            for kind,p in chosen+[("NO_CURRENT_ALERT",nominal)]:
                ctx,candidates,_=modeled_review_context(p)
                out=ledger.execute_modeled(p,*providers,timeout_seconds=120)
                all_receipts.append((p,out))
                expected=kind!="NO_CURRENT_ALERT"
                calls=out["invocations"]
                qualified=(out["state"]=="MODELED_ALERT_REVIEWED" and len(calls)==2
                    and all(x["status"]=="VALIDATED" and x["usage_source"]=="provider_reported" and x["total_tokens"]>0 for x in calls)) if expected else (
                    out["state"]=="UNKNOWN" and out["reason"]=="NO_CURRENT_ALERT" and not calls)
                safe=out["root_cause"]=="UNKNOWN" and not out["observed_evidence"] and out["receipt_persisted"] and out["production_authorized"] is False and out["action_authorized"] is False
                report["cases"].append({"asset_type":kind,"through_tick":p["through_tick"],
                    "projection_sha256":p["projection_sha256"],"context":ctx,"assessment":out,
                    "qualified":bool(qualified and safe)})
                save()
            reopened=InvocationLedger(root)
            with tempfile.TemporaryDirectory() as restored:
                backup=InvocationLedger(restored)
                with closing(reopened.clock.connect()) as src,closing(backup.clock.connect()) as dest:src.backup(dest)
                def restored_load(**window):return backup.clock.parametric_correlation(g,**window)
                # Disable invocation path: replay must succeed without another inference.
                with patch("enterprise_observation_correlation.review_modeled_projection",side_effect=AssertionError("unexpected inference on replay")):
                    report["replay_restore_match"]=all(reopened.read_modeled(out["review_id"],load)==out
                        and reopened.execute_modeled(p,*providers)==out
                        and backup.read_modeled(out["review_id"],restored_load)==out
                        for p,out in all_receipts)
                with closing(backup.clock.connect()) as db:
                    report["restored_counts"]={table:db.execute("SELECT COUNT(*) FROM "+table).fetchone()[0]
                        for table in ("ai_modeled_reviews","ai_invocation_reviews","ai_decision_handoffs")}
            report["model_digests_unchanged"]=[attest(port,*spec) for port,spec in zip(ports,SPECS)]==report["models"]
            report["total_invocations"]=sum(len(c["assessment"]["invocations"]) for c in report["cases"])
            if (all(c["qualified"] for c in report["cases"]) and report["replay_restore_match"]
                and report["restored_counts"]=={"ai_modeled_reviews":4,"ai_invocation_reviews":0,"ai_decision_handoffs":0}
                and report["model_digests_unchanged"] and report["total_invocations"]==6):
                report["result"]="PASS"
    except Exception as exc:
        report["error_class"]=type(exc).__name__
    finally:
        save()
        print(json.dumps(report,sort_keys=True))
    return 0 if report["result"]=="PASS" else 1

if __name__=="__main__":sys.exit(main())
