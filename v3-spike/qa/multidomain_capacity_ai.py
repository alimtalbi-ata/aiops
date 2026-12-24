"""Real model review of verified, simultaneous archive windows; advisory only."""
import json, os, re, sys, threading
from contextlib import contextmanager, ExitStack
from datetime import datetime, timezone
import time
from lab_capacity_fixtures import CapacityFixture
from multidomain_capacity_persistence import ROOTS
from urllib.request import Request, build_opener, ProxyHandler
from ai_invocation_ledger import InvocationLedger
from dual_model_advisory import NoRedirect
from enterprise_clock import EnterpriseClock
from enterprise_context import digest
from http_demo import server
from model_attestation import SPECS, attest
from rag_model_advisory import prepare
from lab_context import get

def product_ports():
    ports={}
    for service in ("core","twin","evidence","policy"):
        raw=os.environ["CAPACITY_PRODUCT_"+service.upper()+"_PORT"]
        if not re.fullmatch(r"[0-9]{4,5}",raw):
            raise ValueError("invalid captured product port")
        p=int(raw)
        if not 1024<=p<=65535 or p in (7770,7777,7790):
            raise ValueError("non-isolated product port")
        # No Docker discovery after the model daemon switches context.
        get(p,"/health")
        ports[service]=p
    if len(set(ports.values()))!=len(ports):
        raise ValueError("product service port collision")
    return ports

@contextmanager
def gamma(providers,product,*,clock_root=None):
    clock=EnterpriseClock(clock_root if clock_root is not None else os.environ["V3_ROOT"])
    with server(core_config=(product["core"],os.environ["V3_LAB_TOKEN"],"RUN-CI-CONTEXT"),
                context_config=(product["twin"],product["evidence"],"NODE-CI-ROOT","INC-CI-CONTEXT"),
                policy_port=product["policy"],enterprise_clock=clock,ai_providers=providers) as http:
        t=threading.Thread(target=http.serve_forever,daemon=True);t.start()
        origin=f"http://127.0.0.1:{http.server_port}"
        def call(path,payload):
            req=Request(origin+path,data=json.dumps(payload).encode(),
                        headers={"Origin":origin,"Content-Type":"application/json"})
            with build_opener(ProxyHandler({}),NoRedirect()).open(req,timeout=260) as response:
                return json.load(response)
        try:yield clock,call,origin
        finally:http.shutdown();t.join(5)

@contextmanager
def overlapping_live_faults(call):
    """Three independently probed live LAB fixtures with overlapping windows.

    No owner endpoint, admission, action call or fabricated shared timestamp.
    CPU is a liveness proxy, disk a logical quota, SQL a simulated pool.
    """
    with ExitStack() as stack:
        targets={kind:stack.enter_context(CapacityFixture(kind,orchestrated=True,model_review=True))
                 for kind in ROOTS}
        def sample(target,phase):
            probe=target.probe()
            stamp=datetime.now(timezone.utc)
            return {"phase":phase,"probe":probe,"measured_at":stamp.isoformat(),
                    "stamp":stamp.strftime("%Y-%m-%dT%H:%M:%SZ")}
        baseline={kind:sample(target,"baseline") for kind,target in targets.items()}
        time.sleep(1.05)
        for target in targets.values():target.inject()
        faults={kind:sample(target,"fault") for kind,target in targets.items()}
        assert max(v["measured_at"] for v in baseline.values())<min(v["measured_at"] for v in faults.values())
        cases=[]
        for kind,target in targets.items():
            resource=ROOTS[kind]
            rows=[]
            for record in (baseline[kind],faults[kind]):
                msg=json.dumps({"classification":target.classification,"phase":record["phase"],
                    "probe":record["probe"],"measured_at":record["measured_at"]},sort_keys=True,separators=(",",":"))
                assert len(msg)<=256
                rows.append({"id":"overlap-"+target.target_id+"-"+record["phase"],"kind":"event",
                    "source":"lab-overlap-live-probe","resource":resource,"tenant":"synthetic-demo",
                    "synthetic":True,"severity":"critical" if record["phase"]=="fault" else "warning",
                    "enterprise":{"asset_id":resource,"occurred_at":record["stamp"],"message":msg}})
            persisted=call("/api/v1/ingest/create",rows)
            run=persisted["core"]["run"]
            assert run["mode"]=="DEMO" and len(persisted["stored_evidence"])==2
            cases.append({"incident_type":kind,"run_id":run["run_id"],"incident_id":run["incident_id"],
                "classification":target.classification,"baseline":baseline[kind],"fault":faults[kind],
                "evidence":[{"evidence_id":e["evidence_id"],"payload_hash":e["payload_hash"]}
                            for e in persisted["stored_evidence"]]})
        assert len({c["run_id"] for c in cases})==3 and len({e["evidence_id"] for c in cases for e in c["evidence"]})==6
        proof={"classification":"SYNTHETIC_LAB_OVERLAPPING_LIVE_PROBES","cases":cases,
               "run_ids":sorted(c["run_id"] for c in cases),"production_authorized":False}
        yield proof
        # The three owned faults must still be present after model review.
        # ExitStack cleanup is not a remediation and happens only after proof.
        for kind,target in targets.items():
            assert target.attempts==0 and target.probe()==faults[kind]["probe"]
        proof.update({"faults_still_present":True,"action_attempts":0,
                      "worker_submissions":0,"owner_endpoint_attached":False})

def main(path,ports):
    assert os.environ["GITHUB_ACTIONS"]=="true" and os.environ["RUNNER_ENVIRONMENT"]=="github-hosted"
    assert os.environ["V3_ROOT"]=="/tmp/aiops-v3-ci" and len(set(ports))==2
    assert all(1024<=p<=65535 and p not in (7770,7777,7790) for p in ports)
    with open(path) as f: archive=json.load(f)
    assert archive["source_sha"]==os.environ["GITHUB_SHA"] and archive["result"]=="PASS_ARCHIVE_ONLY"
    assert archive["runs"]==24 and archive["evidence"]==72
    product=product_ports()
    if set(product.values())&set(ports):raise ValueError("model/product port collision")
    providers={role:{"endpoint":f"http://127.0.0.1:{p}/v1/chat/completions","model":spec[0]}
               for role,p,spec in zip(("analyst","critic"),ports,SPECS)}
    from pathlib import Path
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"kit"))
    from capacity_client_advisory import attest_providers
    attestations=attest_providers(providers,tuple(product.values()))
    ledger=InvocationLedger(os.environ["V3_ROOT"])
    reviews=[]
    with gamma(providers,product) as (clock,call,_):
        windows=archive["historical_windows"]
        selected=[windows[i] for i in (0,7)]
        # Negative control: two distinct Runs on the same asset have no
        # cross-resource dependency hypothesis, hence no provider invocation.
        same=[r["run_id"] for r in archive["incidents"] if r["incident_type"]=="CPU_SATURATION"][:2]
        def review_window(window):
            ids=sorted(window["run_ids"])
            payload={"run_ids":ids,"window_seconds":120}
            history=call("/api/v1/enterprise-correlation/historical",payload)
            if "history_sha256" in window:assert digest(history)==window["history_sha256"]
            if window["pattern"]=="live_overlapping_faults":
                expected={e["evidence_id"]:(c["run_id"],c["incident_id"],e["payload_hash"])
                          for c in window["cases"] for e in c["evidence"]}
                refs=[ref for group in history["groups"] for signal in group["signals"] for ref in signal["evidence_refs"]]
                actual={e["evidence_id"]:(e["run_id"],e["incident_id"],e["payload_hash"]) for e in refs}
                assert len(refs)==len(actual)==len(expected)==6 and actual==expected
                assert history["verified_evidence_count"]==6 and history["causality_established"] is False
            context=prepare(history,clock)
            negative=window["pattern"]=="same_resource_negative"
            assert all(not c["reference_context"] and c["temporal_order"]=="OVERLAPPING_OR_SIMULTANEOUS" for c in context["candidates"])
            assert bool(context["candidates"]) is not negative
            assert call("/api/v1/ai-telemetry",{"run_ids":ids})["state"]=="NO_RECEIPTS"
            response=call("/api/v1/enterprise-correlation/ai-review",payload)
            assessment=response["assessment"]
            assert response["run_ids"]==ids and response["operational_decision"]=="DENY"
            assert assessment["context_sha256"]==digest(context) and assessment["root_cause"]=="UNKNOWN"
            assert assessment["causality_established"] is False and assessment["production_authorized"] is False
            assert assessment["state"] in ("UNKNOWN","DISPUTED")
            calls=assessment["invocations"]
            if negative:assert not calls
            else:
                assert 1<=len(calls)<=2 and calls[0]["role"]=="ANALYST"
                assert all(c["status"]=="VALIDATED" and c["retry_count"]==0 for c in calls)
                assert [c["model"] for c in calls]==[s[0] for s in SPECS[:len(calls)]]
                if assessment["analyst"]["verdict"]!="ABSTAIN":
                    assert len(calls)==2 and calls[1]["role"]=="CRITIC"
            for role in ("analyst","critic"):
                answer=assessment[role]
                if answer is not None:
                    assert answer["reference_ids"]==[]
                    if answer["candidate_id"] is not None:
                        chosen=next(c for c in context["candidates"] if c["candidate_id"]==answer["candidate_id"])
                        assert answer["evidence_ids"]==chosen["evidence_ids"]
            saved=ledger.read(response["review_id"])
            assert saved["receipt_sha256"]==response["receipt_sha256"]
            assert saved["record"]["invocations"]==calls and saved["record"]["run_ids"]==ids
            handoff=ledger.read_decision(response["review_id"])
            assert handoff["decision"]["action_authorized"] is False
            decision=call("/api/v1/ai-decision",{"run_ids":ids,"review_id":response["review_id"]})
            assert decision["decision"]==handoff["decision"] and decision["decision_sha256"]==handoff["decision_sha256"]
            assert decision["action_authorized"] is False and decision["inference_performed"] is False
            telemetry=call("/api/v1/ai-telemetry",{"run_ids":ids})
            assert telemetry["review_count"]==1 and telemetry["invocation_count"]==len(calls)
            reviews.append({"pattern":window["pattern"],"run_ids":ids,"review_id":response["review_id"],
                            "receipt":saved,"handoff":handoff,"decision_readback":decision,"telemetry":telemetry,
                            "state":assessment["state"],"reference_count":0,"invocations":calls})
        for window in selected+[{"pattern":"same_resource_negative","run_ids":same}]:
            review_window(window)
        with overlapping_live_faults(call) as live:
            review_window({"pattern":"live_overlapping_faults",**live})
            live["review_id"]=reviews[-1]["review_id"]
            live["review_state"]=reviews[-1]["state"]
    # Recreate GAMMA and ledger; do not infer again during readback.
    with gamma(None,product) as (_,call,origin):
        reopened=InvocationLedger(os.environ["V3_ROOT"])
        for review in reviews:
            assert reopened.read(review["review_id"])==review["receipt"]
            assert reopened.read_decision(review["review_id"])==review["handoff"]
            assert call("/api/v1/ai-decision",{"run_ids":review["run_ids"],"review_id":review["review_id"]})==review["decision_readback"]
            assert call("/api/v1/ai-telemetry",{"run_ids":review["run_ids"]})==review["telemetry"]
        # Exercise the actual operator page after provider shutdown (readback only).
        from pathlib import Path
        from playwright.sync_api import sync_playwright
        browser_dir=Path(os.environ["CAPACITY_BROWSER_DIR"])
        browser_dir.mkdir(parents=True,exist_ok=True)
        with sync_playwright() as pw:
            browser=pw.chromium.launch()
            page=browser.new_page(viewport={"width":1600,"height":1000})
            # The operator workspace keeps technical panels closed by default.
            # Use its supported deep link, not forced interaction with hidden fields.
            page.goto(origin+"/#ai-telemetry")
            page.locator("#ai-telemetry-runs").wait_for(state="visible")
            for review in reviews:
                page.locator("#ai-telemetry-runs").fill("\n".join(review["run_ids"]))
                page.locator("#ai-telemetry-read").click()
                page.get_by_role("button",name="Read decision "+review["review_id"],exact=True).click(timeout=15000)
                page.wait_for_function("document.querySelector('#ai-decision-state').textContent.includes('Persisted decision verified')")
                shown=page.locator("#ai-decision-result").inner_text()
                assert review["review_id"] in shown and review["handoff"]["decision_sha256"] in shown
                assert "Policy DENY" in shown
                page.locator("#ai-telemetry").scroll_into_view_if_needed()
                page.screenshot(path=str(browser_dir/("decision-"+str(review["pattern"])+".png")))
                page.locator("#ai-telemetry-runs").fill(review["run_ids"][0])
                assert page.locator("#ai-decision-result").inner_text()==""
                assert page.locator("#ai-decision-list button").count()==0
            browser.close()
    return {"classification":"V3_MULTIDOMAIN_ARCHIVE_REAL_ADVISORY","source_sha":archive["source_sha"],
            "result":"PASS_ADVISORY_ONLY","model_attestations":attestations,"reviews":reviews,"live_overlap":live,
            "invocations":sum(len(r["invocations"]) for r in reviews),
            "critic_invocations":sum(c["role"]=="CRITIC" for r in reviews for c in r["invocations"]),
            "browser_readback":"PASS","worker":"NOT_RUN","learn":"NOT_RUN","production_authorized":False}

if __name__=="__main__":
    assert len(sys.argv)==4
    print(json.dumps(main(sys.argv[1],[int(x) for x in sys.argv[2:]]),sort_keys=True))
