"""E28 actual synthetic Core/Evidence/Twin -> local Ollama -> GAMMA.
CI only, fresh dedicated root, no fixture provider or mocked history.
Never upload configuration, tokens, raw prompts or database dumps.
"""
import argparse,json,os,re,subprocess,sys,tempfile,time
from pathlib import Path
from urllib.request import Request,build_opener,ProxyHandler
from contextlib import contextmanager,closing
from playwright.sync_api import sync_playwright,expect
from dual_model_advisory import NoRedirect,config
from poc_real_dual_model import SPECS,IMAGE,attest
from poc_real_rag import qualify
from rag_model_advisory import prepare
from e17_readback import canonical_verification
from enterprise_context import digest
from ai_invocation_ledger import InvocationLedger
from gamma_ai_telemetry import bounded_metrics
from gamma_browser_evidence import BrowserEvidence

KIT=Path(__file__).resolve().parent.parent/"kit"
def call(origin,path,data=None):
    if not re.fullmatch(r"http://127\.0\.0\.1:[0-9]{4,5}",origin):raise ValueError("non-local origin")
    req=Request(origin+path,data=None if data is None else json.dumps(data).encode(),
        headers={"Origin":origin,"Content-Type":"application/json"})
    with build_opener(ProxyHandler({}),NoRedirect()).open(req,timeout=30) as resp:
        return json.load(resp)

@contextmanager
def gamma(*, sre=False):
    with tempfile.TemporaryFile(mode="w+b") as output:
        p=subprocess.Popen([sys.executable,str(KIT/"poc-gamma.py")]+(["--sre-advisory-ci"] if sre else []),stdout=output,stderr=output)
        try:
            origin=None
            for _ in range(60):
                if p.poll() is not None:raise ValueError("launcher exited")
                output.seek(0)
                data=output.read(65536).decode(errors="replace")
                found=re.search(r"^POC GAMMA: (http://127\.0\.0\.1:[0-9]{4,5})$",data,re.M)
                if found:origin=found[1];break
                time.sleep(1)
            if origin is None or int(origin.rsplit(":",1)[1]) in (7770,7777,7790):raise ValueError("launcher unavailable")
            yield origin
        finally:
            p.terminate()
            try:p.wait(timeout=10)
            except subprocess.TimeoutExpired:p.kill();p.wait(timeout=10)

def snapshot(root):
    import hashlib
    project="aiops-v3-poc-"+hashlib.sha256(str(root).encode()).hexdigest()[:12]
    compose=["docker","compose","--project-name",project,"--env-file",str(root/"poc.env"),"-f",str(KIT/"compose.poc-source.yml")]
    out={}
    for table in ("runs","run_events","evidence","gates","twin_nodes","twin_edges","command_receipts","execution_receipts"):
        query="select count(*), md5(coalesce(string_agg(to_jsonb(t)::text, '|' order by to_jsonb(t)::text), '')) from aiops."+table+" t"
        value=subprocess.check_output(compose+["exec","-T","postgres","psql","-v","ON_ERROR_STOP=1","-U","aiops","-d","aiops","-Atc",query],text=True,timeout=30).strip()
        if not re.fullmatch(r"[0-9]+\|[a-f0-9]{32}",value):raise ValueError("snapshot invalid")
        out[table]=value
    return out

def seed(origin, *, sre_clock=None):
    if call(origin,"/api/v1/enterprise-clock")["current_tick"]!=0:raise ValueError("fresh clock required")
    selected={}
    scenarios=("K8S_CAPACITY","POD_CRASH_LOOP") if sre_clock is not None else ("WAN_LOSS","CPU_SATURATION")
    for tick in range(1,4):
        call(origin,"/api/v1/enterprise-clock/advance",{"expected_tick":tick})
        if sre_clock is not None and tick<3:
            from sre_catalog_activation import persist_candidate,record_approval
            for resource in ("NODE-CI-ENT-K8S-PAR","NODE-CI-ENT-POD-PAY"):
                (persist_candidate if tick==1 else record_approval)(sre_clock,resource)
            continue
        capture=call(origin,"/api/v1/enterprise-clock/capture-scenarios",{"expected_tick":tick})
        if capture["state"]!="PUBLISHED":raise ValueError("publication failed")
        for r in capture["incidents"]:
            if r["scenario_id"] in scenarios:selected[r["scenario_id"]]=r
    if set(selected)!=set(scenarios):raise ValueError("campaign incomplete")
    ids=sorted(r["run_id"] for r in selected.values())
    payload={"run_ids":ids,"window_seconds":240}
    history=call(origin,"/api/v1/enterprise-correlation/historical",payload)
    actual={(r["run_id"],r["evidence_id"],r["payload_hash"]) for g in history["groups"] for signal in g["signals"] for r in signal["evidence_refs"]}
    expected={(r["run_id"],e["evidence_id"],e["payload_hash"]) for r in selected.values() for e in r["evidence"]}
    if len(actual)!=8 or actual!=expected or history["verified_evidence_count"]!=8:raise ValueError("Evidence mismatch")
    return payload,history

def measured_abstention(origin,root,captures):
    # Reuse the actual isolated HTTP measurement harness, not modeled scenarios.
    # This pair has explicitly distinct application scopes: no causal candidate.
    raw=subprocess.check_output([sys.executable,str(KIT/"poc-multiasset-observed.py"),origin],
                                text=True,timeout=180)
    measured=json.loads(raw)
    incidents=measured["incidents"]
    if (measured["classification"]!="MULTIASSET_MEASURED_SYNTHETIC_LAB"
        or measured["result"]!="PASS" or measured["production_authorized"] is not False
        or len(incidents)!=2 or len({i["application"] for i in incidents})!=2
        or not all(i["baseline_ms"]>0 and i["incident_ms"]>2*i["baseline_ms"] for i in incidents)):
        raise ValueError("measured independent pair invalid")
    ids=sorted(i["run_id"] for i in incidents)
    if len(set(ids))!=2 or len({i["incident_id"] for i in incidents})!=2:
        raise ValueError("duplicate measured identity")
    payload={"run_ids":ids,"window_seconds":240}
    history=call(origin,"/api/v1/enterprise-correlation/historical",payload)
    actual={(r["run_id"],r["incident_id"],r["evidence_id"],r["payload_hash"])
            for g in history["groups"] for signal in g["signals"] for r in signal["evidence_refs"]}
    expected={(i["run_id"],i["incident_id"],eid,sha) for i in incidents for eid,sha in i["evidence_sha256"].items()}
    if (history["run_ids"]!=ids or len(expected)!=8 or actual!=expected
        or history["verified_evidence_count"]!=8 or history["undated"]):
        raise ValueError("measured historical evidence mismatch")
    ledger=InvocationLedger(root)
    context=prepare(history,ledger.clock)
    if context["candidates"]:
        raise ValueError("independent measured applications unexpectedly correlated")
    if call(origin,"/api/v1/ai-telemetry",{"run_ids":ids})["state"]!="NO_RECEIPTS":
        raise ValueError("unexpected prior measured review")
    before=snapshot(root)
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True)
        try:
            page=browser.new_page(viewport={"width":390,"height":800})
            requests=[]
            page.on("request",lambda req:requests.append(req.url)
                    if req.url==origin+"/api/v1/enterprise-correlation/ai-review" else None)
            page.goto(origin)
            expect(page.locator("#ai-runtime-review")).to_be_enabled(timeout=10000)
            page.locator("#overview-persisted-refresh").click()
            expect(page.locator("#overview-persisted-status")).to_contain_text("persisted DEMO runs")
            for rid in ids:
                incident=next(i for i in incidents if i["run_id"]==rid)
                page.locator("#overview-persisted").select_option(rid)
                page.locator("#overview-persisted-open").click()
                expect(page.locator("#overview-content")).to_be_visible(timeout=30000)
                expect(page.locator("#overview-identity")).to_contain_text(incident["incident_id"])
                for eid,sha in incident["evidence_sha256"].items():
                    expect(page.locator("#overview-evidence")).to_contain_text(eid+" · "+sha)
                page.locator("#overview-ai-add").click()
            assert page.locator("#assessment-runs").input_value().split()==ids
            assert not requests
            page.locator("#assessment-window").fill("240")
            with page.expect_response(lambda r:r.url==origin+"/api/v1/enterprise-correlation/ai-review",timeout=30000) as event:
                page.locator("#ai-runtime-review").click()
            response=event.value
            if not response.ok:raise ValueError("measured review failed")
            result=response.json()
            out=result["assessment"]
            assert len(requests)==1 and result["run_ids"]==ids
            assert out["state"]=="UNKNOWN" and out["root_cause"]=="UNKNOWN" and out["confidence"] is None
            assert out["invocations"]==[] and out["analyst"] is None and out["critic"] is None
            assert out["context_sha256"]==digest(context) and out["operational_decision"]=="DENY"
            assert out["production_authorized"] is False and out["causality_established"] is False
            expect(page.locator("#overview-ai-result")).to_contain_text("No model invocation recorded")
            expect(page.locator("#overview-ai-result")).to_contain_text(result["receipt_sha256"])
            page.locator("#overview-ai-details").evaluate("(e)=>e.open=true")
            captures.capture(page,"measured-abstention","#overview-ai-result",verdict="UNKNOWN")
        finally:browser.close()
    telemetry=call(origin,"/api/v1/ai-telemetry",{"run_ids":ids})
    stored=ledger.read(result["review_id"])
    assert telemetry["review_count"]==1 and telemetry["invocation_count"]==0 and telemetry["groups"]==[]
    assert stored["record"]["run_ids"]==ids and stored["record"]["invocations"]==[]
    assert stored["receipt_sha256"]==result["receipt_sha256"]==telemetry["reviews"][0]["receipt_sha256"]
    assert before==snapshot(root), "measured advisory changed Core/Evidence"
    return {"classification":"MEASURED_PAIR_ADVISORY_ABSTENTION","result":"PASS",
            "run_ids":ids,"incidents":incidents,"verified_evidence_count":8,
            "review_id":result["review_id"],"receipt_sha256":result["receipt_sha256"],
            "context_sha256":digest(context),"state":"UNKNOWN","invocation_count":0,
            "production_authorized":False,"operational_decision":"DENY",
            "worker_e17_linked":False},payload,history,telemetry,stored

def same_linked_view(actual,expected):
    # All fields other than the two unordered Evidence arrays must still match.
    def normalized(view):
        return json.dumps({**view,"verification":json.loads(canonical_verification(view["verification"]))},
                          sort_keys=True,separators=(",",":"),allow_nan=False)
    return normalized(actual)==normalized(expected)

def linked_worker_review(origin,root,campaign,captures):
    from urllib.parse import urlencode
    assert campaign["classification"]=="V3_E17_LINKED_PRODUCT_CAMPAIGN"
    assert campaign["result"]=="PASS" and campaign["production_authorized"] is False
    assert campaign["distinct_runs"]==4 and len(campaign["episodes"])==2
    episodes=campaign["episodes"]
    assert [ep["verification"]["status"] for ep in episodes]==["RECOVERED","NOT_RECOVERED"]
    assert all(ep["activity_executor"]=="V3_PRODUCT_WORKER" for ep in episodes)
    ids=sorted(ep["workflow_id"] for ep in episodes)
    all_runs={r for ep in episodes for r in (ep["workflow_id"],ep["verification"]["comparison_run_id"])}
    assert len(all_runs)==4
    payload={"run_ids":ids,"window_seconds":240}
    history=call(origin,"/api/v1/enterprise-correlation/historical",payload)
    expected={(ep["workflow_id"],ep["action_receipt"]["binding"]["incident_id"],e["evidence_id"],e["payload_hash"])
              for ep in episodes for e in ep["verification"]["original_evidence"]}
    actual={(r["run_id"],r["incident_id"],r["evidence_id"],r["payload_hash"])
            for g in history["groups"] for sig in g["signals"] for r in sig["evidence_refs"]}
    assert history["run_ids"]==ids and actual==expected and history["verified_evidence_count"]==len(expected)
    assert not history["undated"]
    ledger=InvocationLedger(root)
    context=prepare(history,ledger.clock)
    # Both episodes concern the same LAB resource: do not invent a dependency.
    assert not context["candidates"]
    assert call(origin,"/api/v1/ai-telemetry",{"run_ids":ids})["state"]=="NO_RECEIPTS"
    before=snapshot(root)
    views={}
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True)
        try:
            page=browser.new_page(viewport={"width":390,"height":800})
            reviews=[]
            page.on("request",lambda req:reviews.append(req.url)
                    if req.url==origin+"/api/v1/enterprise-correlation/ai-review" else None)
            page.goto(origin)
            expect(page.locator("#ai-runtime-review")).to_be_enabled(timeout=10000)
            page.locator("#overview-persisted-refresh").click()
            expect(page.locator("#overview-persisted-status")).to_contain_text("persisted DEMO runs")
            for rid in ids:
                ep=next(e for e in episodes if e["workflow_id"]==rid)
                v=ep["verification"]
                page.locator("#overview-persisted").select_option(rid)
                page.locator("#overview-persisted-open").click()
                expect(page.locator("#overview-content")).to_be_visible(timeout=30000)
                expect(page.locator("#overview-identity")).to_contain_text(ep["action_receipt"]["binding"]["incident_id"])
                for e in v["original_evidence"]:
                    expect(page.locator("#overview-evidence")).to_contain_text(e["evidence_id"]+" · "+e["payload_hash"])
                page.get_by_text("Evidence identifiers and SHA-256",exact=True).click()
                prefix=v["status"].lower().replace("_","-")
                captures.capture(page,prefix+"-01-context","#overview-content",run_id=rid)
                page.locator("#overview-timeline-open").click()
                expect(page.locator("#timeline-state")).to_contain_text(rid,timeout=30000)
                captures.capture(page,prefix+"-02-timeline","#timeline-signals",run_id=rid)
                page.locator("#overview-ai-add").click()
                page.locator("#overview-verify-open").click()
                page.locator("#e17-catalog-read").click()
                expect(page.locator("#e17-catalog-state")).to_contain_text("distinct candidates")
                page.locator("#e17-catalog-choice").select_option(v["comparison_run_id"])
                path="/api/v1/e17/recovery?"+urlencode({"original_run_id":rid,"comparison_run_id":v["comparison_run_id"]})
                with page.expect_response(lambda r:r.url==origin+path,timeout=45000) as event:
                    page.locator("#e17-read").click()
                response=event.value
                assert response.ok
                view=response.json()
                assert canonical_verification(view["verification"])==canonical_verification(v) and view["worker"]["action_receipt"]==ep["action_receipt"]
                assert view["worker"]["action_receipt_sha256"]==ep["action_receipt_sha256"]
                expect(page.locator("#e17-state")).to_have_text(v["status"]+" — server-verified synthetic lab measurements / DENY")
                expect(page.locator("#e17-chart")).to_be_visible()
                captures.capture(page,prefix+"-03-verify","#e17-recovery",run_id=rid,verdict=v["status"])
                views[path]=view
            assert page.locator("#assessment-runs").input_value().split()==ids and not reviews
            page.locator("#assessment-window").fill("240")
            with page.expect_response(lambda r:r.url==origin+"/api/v1/enterprise-correlation/ai-review",timeout=30000) as event:
                page.locator("#ai-runtime-review").click()
            response=event.value
            assert response.ok
            result=response.json()
            out=result["assessment"]
            assert len(reviews)==1 and result["run_ids"]==ids
            assert out["state"]=="UNKNOWN" and out["root_cause"]=="UNKNOWN" and out["confidence"] is None
            assert out["invocations"]==[] and out["operational_decision"]=="DENY"
            assert out["context_sha256"]==digest(context) and out["production_authorized"] is False
            expect(page.locator("#overview-ai-result")).to_contain_text(result["receipt_sha256"])
            expect(page.locator("#overview-ai-result")).to_contain_text("No model invocation recorded")
            page.locator("#overview-ai-details").evaluate("(e)=>e.open=true")
            captures.capture(page,"linked-04-ai-abstention","#overview-ai-result",verdict="UNKNOWN")
        finally:browser.close()
    telemetry=call(origin,"/api/v1/ai-telemetry",{"run_ids":ids})
    stored=ledger.read(result["review_id"])
    assert stored["record"]["run_ids"]==ids and stored["record"]["invocations"]==[]
    assert stored["receipt_sha256"]==result["receipt_sha256"]==telemetry["reviews"][0]["receipt_sha256"]
    assert telemetry["review_count"]==1 and telemetry["invocation_count"]==0 and before==snapshot(root)
    return {"classification":"LINKED_PRODUCT_WORKER_ADVISORY_ABSTENTION","result":"PASS",
            "run_ids":ids,"all_run_ids":sorted(all_runs),"verified_evidence_count":len(expected),
            "review_id":result["review_id"],"receipt_sha256":result["receipt_sha256"],
            "context_sha256":digest(context),"state":"UNKNOWN","invocation_count":0,
            "worker_e17_linked":True,"production_authorized":False,"operational_decision":"DENY"},payload,history,telemetry,stored,views

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--analyst-port",type=int,required=True)
    parser.add_argument("--critic-port",type=int,required=True)
    parser.add_argument("--report",type=Path,required=True)
    parser.add_argument("--worker-campaign",type=Path,required=True)
    args=parser.parse_args()
    root=Path(os.environ["V3_ROOT"])
    if os.environ.get("GITHUB_ACTIONS")!="true" or root!=Path("/tmp/aiops-v3-e28-ci") or root.resolve()!=root:raise ValueError("dedicated CI only")
    if args.worker_campaign!=root/"linked-worker-campaign.json" or args.worker_campaign.is_symlink():raise ValueError("fixed campaign receipt required")
    campaign=json.loads(args.worker_campaign.read_text())
    ports=(args.analyst_port,args.critic_port)
    providers=[config({"endpoint":"http://127.0.0.1:%d/v1/chat/completions"%p,"model":s[0]}) for p,s in zip(ports,SPECS)]
    if len(set(ports))!=2:raise ValueError("distinct providers required")
    report={"classification":"E28_REAL_GAMMA_CORE_EVIDENCE_RAG_EXPERIMENT","result":"FAIL","source_sha":os.environ.get("E28_SOURCE_SHA"),
            "image":IMAGE,"production_authorized":False,"model_independence_attested":False,"tenant_acl_qualified":False}
    def save():
        args.report.parent.mkdir(parents=True,exist_ok=True)
        tmp=args.report.with_suffix(".tmp");tmp.write_text(json.dumps(report,indent=2,sort_keys=True)+"\n");tmp.replace(args.report)
    save()
    captures=BrowserEvidence(args.report.parent/"chromium-real",os.environ["E28_SOURCE_SHA"],"REAL_LAB_USER_READBACK_AND_AI")
    config_path=root/"ai-runtime.json"
    created=False
    try:
        report["models"]=[attest(p,*s) for p,s in zip(ports,SPECS)]
        with os.fdopen(os.open(config_path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600),"w") as f:
            created=True;json.dump(dict(zip(("analyst","critic"),providers)),f)
        with gamma() as origin:
            payload,history=seed(origin)
            ids=payload["run_ids"]
            ledger=InvocationLedger(root)
            context=prepare(history,ledger.clock)
            if len(context["candidates"])!=1 or not context["candidates"][0]["reference_context"]:raise ValueError("missing candidate or approved reference")
            report.update(run_ids=ids,verified_evidence_count=8,context_sha256=digest(context))
            before=snapshot(root)
            if call(origin,"/api/v1/ai-telemetry",{"run_ids":ids})["state"]!="NO_RECEIPTS":raise ValueError("unexpected prior review")
            save()
            with sync_playwright() as p:
                browser=p.chromium.launch(headless=True)
                try:
                    page=browser.new_page(viewport={"width":390,"height":800})
                    review_requests=[]
                    page.on("request", lambda req: review_requests.append(req.url)
                            if req.url==origin+"/api/v1/enterprise-correlation/ai-review" else None)
                    page.goto(origin)
                    expect(page.locator("#ai-runtime-review")).to_be_enabled(timeout=10000)
                    page.locator("#overview-persisted-refresh").click()
                    expect(page.locator("#overview-persisted-status")).to_contain_text("persisted DEMO runs")
                    captures.capture(page,"ai-01-catalogue","#operator-overview")
                    for index,rid in enumerate(ids,1):
                        page.locator("#overview-persisted").select_option(rid)
                        page.locator("#overview-persisted-open").click()
                        expect(page.locator("#overview-content")).to_be_visible(timeout=30000)
                        expect(page.locator("#overview-identity")).to_contain_text(rid)
                        captures.capture(page,"ai-02-context-%d"%index,"#overview-content",run_id=rid)
                        page.locator("#overview-ai-add").click()
                        expect(page.locator("#overview-ai-scope")).to_contain_text(
                            "Selected Run added to scope (%d/5). No inference performed." % index)
                    assert page.locator("#assessment-runs").input_value().split()==ids
                    assert not review_requests, "catalogue selection triggered implicit inference"
                    assert call(origin,"/api/v1/ai-telemetry",{"run_ids":ids})["state"]=="NO_RECEIPTS"
                    report["catalogue_selection_without_typed_ids"]=True
                    page.locator("#assessment-window").fill("240")
                    with page.expect_response(lambda r:r.url==origin+"/api/v1/enterprise-correlation/ai-review",timeout=280000) as event:
                        page.locator("#ai-runtime-review").click()
                    response=event.value
                    if not response.ok:raise ValueError("review HTTP failure")
                    result=response.json()
                    out=result["assessment"]
                    report["assessment"]=out
                    report["quality"]=qualify(out,context)
                    report["review_id"]=result["review_id"]
                    report["receipt_sha256"]=result["receipt_sha256"]
                    save()
                    expect(page.locator("#ai-runtime-result")).to_contain_text("Persisted receipt verified",timeout=30000)
                    expect(page.locator("#overview-ai-scope")).to_contain_text(result["review_id"])
                    expect(page.locator("#overview-ai-result")).to_contain_text(result["receipt_sha256"])
                    for rid in ids:
                        expect(page.locator("#overview-ai-result")).to_contain_text(rid)
                    assert len(review_requests)==1, "review request repeated"
                    page.locator("#overview-ai-details").evaluate("(e)=>e.open=true")
                    captures.capture(page,"ai-03-review","#ai-runtime",verdict=out["state"])
                    report["overview_linked_receipt_verified"]=True
                    page.locator("#ai-runtime-measures").click()
                    expect(page.locator("#ai-telemetry-result")).to_contain_text(result["review_id"],timeout=30000)
                    captures.capture(page,"ai-04-telemetry","#ai-telemetry")
                    report["browser_receipt_verified"]=True
                finally:browser.close()
            telemetry=call(origin,"/api/v1/ai-telemetry",{"run_ids":ids})
            stored=ledger.read(result["review_id"])
            report["ledger_match"]=(stored["receipt_sha256"]==result["receipt_sha256"] and stored["record"]["invocations"]==out["invocations"]
                and stored["record"]["context_sha256"]==digest(context)==out["context_sha256"] and telemetry["review_count"]==1
                and telemetry["invocation_count"]==len(out["invocations"]) and telemetry["reviews"][0]["receipt_sha256"]==result["receipt_sha256"])
            metrics=bounded_metrics(ledger.clock,ids,[spec[0] for spec in SPECS])
            expected={}
            for invocation in out["invocations"]:
                model=invocation["model"]
                profile="PROFILE_%d"%(1+[spec[0] for spec in SPECS].index(model))
                key=(invocation["role"],profile)
                group=expected.setdefault(key,{"role":key[0],"profile":key[1],"invocations":0,
                    "status_counts":dict.fromkeys(("VALIDATED","REJECTED","UNAVAILABLE_OR_INVALID"),0),
                    "usage_reported_count":0,"reported_partial_total_tokens":None})
                group["invocations"]+=1
                group["status_counts"][invocation["status"]]+=1
                if invocation["usage_source"]=="provider_reported":
                    group["usage_reported_count"]+=1
                    group["reported_partial_total_tokens"]=(group["reported_partial_total_tokens"] or 0)+invocation["total_tokens"]
            for group in expected.values():
                group["usage_unavailable_count"]=group["invocations"]-group["usage_reported_count"]
                group["total_tokens"]=group["reported_partial_total_tokens"] if not group["usage_unavailable_count"] else None
            report["bounded_metrics"]=metrics
            report["bounded_metrics_match"]=(metrics["review_count"]==1 and metrics["invocation_count"]==len(out["invocations"])
                and metrics["groups"]==[expected[k] for k in sorted(expected)] and metrics["model_execution_attested"] is False
                and metrics["production_authorized"] is False and metrics["operational_decision"]=="DENY")
            report["core_evidence_unchanged"]=before==snapshot(root)
            save()
            measured,measured_payload,measured_history,measured_telemetry,measured_stored=measured_abstention(origin,root,captures)
            report["measured_abstention"]=measured
            linked,linked_payload,linked_history,linked_telemetry,linked_stored,linked_views=linked_worker_review(origin,root,campaign,captures)
            report["linked_worker_review"]=linked
            save()
        with gamma() as origin:
            report["restart_readback_match"]=(call(origin,"/api/v1/ai-telemetry",{"run_ids":ids})==telemetry
                and call(origin,"/api/v1/enterprise-correlation/historical",payload)==history
                and InvocationLedger(root).read(result["review_id"])==stored
                and bounded_metrics(InvocationLedger(root).clock,ids,[spec[0] for spec in SPECS])==metrics)
            report["measured_restart_readback_match"]=(call(origin,"/api/v1/ai-telemetry",{"run_ids":measured["run_ids"]})==measured_telemetry
                and call(origin,"/api/v1/enterprise-correlation/historical",measured_payload)==measured_history
                and InvocationLedger(root).read(measured["review_id"])==measured_stored)
            report["linked_restart_readback_match"]=(call(origin,"/api/v1/ai-telemetry",{"run_ids":linked["run_ids"]})==linked_telemetry
                and call(origin,"/api/v1/enterprise-correlation/historical",linked_payload)==linked_history
                and InvocationLedger(root).read(linked["review_id"])==linked_stored
                and all(same_linked_view(call(origin,path),view) for path,view in linked_views.items()))
        report["model_digests_unchanged"]=[attest(p,*s) for p,s in zip(ports,SPECS)]==report["models"]
        if report["quality"]["pass"] and all(report[k] for k in ("browser_receipt_verified","catalogue_selection_without_typed_ids","overview_linked_receipt_verified","ledger_match","bounded_metrics_match","core_evidence_unchanged","restart_readback_match","measured_restart_readback_match","linked_restart_readback_match","model_digests_unchanged")) and report["measured_abstention"]["result"]==report["linked_worker_review"]["result"]=="PASS":report["result"]="PASS"
    except Exception as exc:
        report["error_class"]=type(exc).__name__
    finally:
        if created:config_path.unlink()
        save();print(json.dumps(report,sort_keys=True))
    if report["result"]=="PASS":
        captures.complete()
    return 0 if report["result"]=="PASS" else 1

if __name__=="__main__":sys.exit(main())
