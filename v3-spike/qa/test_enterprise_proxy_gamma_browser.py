"""Chromium desktop test using real handler, SQLite and explicit model/context fixtures."""
from copy import deepcopy
from pathlib import Path
import os
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"vertical"))
from http_demo import server
from ai_invocation_ledger import InvocationLedger
from copilot_context import answer
from lab_enterprise_component_proxies import campaign
from test_enterprise_proxy_ai_review import context,fake,A,C,RID


class ProxyGammaBrowserTests(unittest.TestCase):
    def test_three_desktop_viewports_and_selection_fences(self):
        self.exercise("NETWORK_PACKET_LOSS", "RESTORE_LAB_UDP_ECHO_PROXY",
                      "NODE-CI-ENT-NET-PAR", "LOOPBACK_UDP_ECHO_PROXY",
                      ((1366,768),(1440,900),(1600,1000),(1920,1080)))

    def test_vcenter_hd(self):
        self.exercise("VCENTER_API_DOWN", "RESTORE_LAB_HTTP_MANAGEMENT_PROXY",
                      "NODE-CI-ENT-ESXI-PAR", "LOOPBACK_HTTP_MANAGEMENT_PROXY",
                      ((1920,1080),))

    def exercise(self, kind, action, scope, measurement, sizes):
        from playwright.sync_api import sync_playwright,expect
        ctx=context(campaign(kind,recover=True))
        a=RID
        ia=ctx[0]["run"]["incident_id"]
        b="RUN-"+"B"*16
        ib="INC-CI-INGEST-"+"b"*32
        def reader(rid):
            if rid!=a:raise ValueError("foreign fixture run")
            return deepcopy(ctx)
        historical_fixture=False
        def browser_context(rid,iid):
            c={"classification":"SYNTHETIC_CANONICAL_RUN","production_authorized":False,
               "tenant_acl_qualified":False,"policy":"DENY","rca":"UNKNOWN",
               "run":{"run_id":rid,"incident_id":iid,"mode":"DEMO","status":"CREATED"}}
            d={"classification":"SYNTHETIC_LAB_CONTEXT","run_id":rid,"production_authorized":False,
               "tenant_acl_qualified":False,"policy":"DENY","rca":"UNKNOWN",
               "affected":[{"node_id":ctx[1]["root"],"depth":0}],"evidence":ctx[1]["evidence"]}
            return {"core":c,"context":d,"copilot":answer(c,d),"binding":"VERIFIED_DYNAMIC_LAB_NODE","production_authorized":False,
                    **({"historical_proxy_only":True} if historical_fixture and rid==a else {})}
        catalog={"production_authorized":False,"operational_decision":"DENY",
                 "classification":"SYNTHETIC_GAMMA_INCIDENT_CATALOG","tenant_acl_qualified":False,
                 "bounded":True,"limit":50,"truncated":False,"items":[
                 {"run_id":rid,"incident_id":iid,"mode":"DEMO","status":"CREATED",
                  "severity":"P2","created_at":"2026-01-01T10:00:00Z"} for rid,iid in ((a,ia),(b,ib))]}
        with tempfile.TemporaryDirectory() as root:
            ledger=InvocationLedger(root)
            with patch("enterprise_proxy_ai_review.call",side_effect=fake):
                saved=ledger.execute_enterprise_proxy(reader,a,A,C)
            snapshot=InvocationLedger.enterprise_proxy_snapshot(ledger.clock,reader,a)
            with server(core_config=(18110,"a"*64,a),
                        context_config=(18111,18112,ctx[1]["root"],ia),
                        enterprise_clock=ledger.clock) as http:
                t=threading.Thread(target=http.serve_forever,daemon=True);t.start()
                try:
                    with patch("http_demo.dynamic_context",side_effect=lambda *args,**kwargs:reader(args[2])),patch("enterprise_proxy_ai_review.call") as calls,sync_playwright() as pw:
                        browser=pw.chromium.launch(headless=True)
                        try:
                            for width,height in sizes:
                                historical_fixture=False
                                page=browser.new_page(viewport={"width":width,"height":height})
                                page.route("**/api/v1/incident-catalog",lambda r:r.fulfill(json=catalog))
                                page.route("**/api/v1/incident-context/dynamic?*",lambda r:r.fulfill(json=browser_context(a,ia) if a in r.request.url else browser_context(b,ib)))
                                requests=[]
                                page.on("request",lambda req:requests.append((req.url,req.post_data_json)) if "/api/v1/enterprise-proxy/" in req.url else None)
                                page.goto(f"http://127.0.0.1:{http.server_port}/")
                                page.locator("#overview-persisted-refresh").click()
                                expect(page.locator("#overview-persisted-status")).to_contain_text("2 persisted DEMO runs")
                                button=page.locator("#overview-enterprise-proxy-read")
                                state=page.locator("#overview-enterprise-proxy-state")
                                result=page.locator("#overview-enterprise-proxy-result")
                                def select(rid):
                                    page.locator(".gamma-journey [data-ux=\"0\"]").click()
                                    page.locator("#overview-persisted").select_option(rid)
                                    page.locator("#overview-persisted-open").click()
                                    if historical_fixture:
                                        expect(button).to_be_disabled()
                                        expect(page.locator("#overview-enterprise-history-read")).to_be_enabled()
                                    else:
                                        expect(button).to_be_enabled()
                                select(a)
                                expect(page.locator("#overview-enterprise-history-read")).to_be_disabled()
                                expect(page.locator("#overview-enterprise-history-state")).to_have_text("Historical dossier not available for this run / DENY")
                                self.assertEqual(requests,[])
                                button.click()
                                expect(state).to_contain_text("Persisted Enterprise advisory / DENY")
                                expect(result).to_contain_text(kind)
                                expect(result).to_contain_text("OBSERVATION_SUPPORTED")
                                expect(result).to_contain_text("Root cause UNKNOWN")
                                expect(result).to_contain_text(saved["review_id"])
                                expect(result).to_contain_text("15 tokens")
                                self.assertEqual(requests[-1][1],{"run_id":a})
                                target=os.environ.get("GAMMA_PROXY_SCREENSHOTS")
                                if target and kind == "VCENTER_API_DOWN":
                                    target=str(Path(target)/"vcenter")
                                if target:
                                    Path(target).mkdir(parents=True,exist_ok=True)
                                    page.locator("#overview-enterprise-proxy-panel").screenshot(path=str(Path(target)/f"enterprise-proxy-{width}x{height}.png"))
                                page.locator(".gamma-journey [data-ux=\"0\"]").click()
                                page.locator("#overview-persisted").select_option(b)
                                expect(result).to_be_empty()
                                expect(button).to_be_disabled()
                                page.locator("#overview-persisted-open").click()
                                expect(button).to_be_enabled()
                                button.click()
                                expect(state).to_contain_text("UNKNOWN / DENY")
                                expect(result).to_be_empty()
                                select(a)
                                endpoint="**/api/v1/enterprise-proxy/ai-readback"
                                for field,value in (("run_id",b),("action_authorized",True),("learn_eligible",True)):
                                    bad=deepcopy(snapshot);bad["assessment"][field]=value
                                    page.route(endpoint,lambda r:r.fulfill(json=bad))
                                    button.click()
                                    expect(state).to_contain_text("UNKNOWN / DENY")
                                    expect(result).to_be_empty()
                                    page.unroute(endpoint)
                                # Deliver a valid old response only after the selection has changed.
                                def late(route):
                                    page.locator(".gamma-journey [data-ux=\"0\"]").click()
                                    page.locator("#overview-persisted").select_option(b)
                                    route.fulfill(json=snapshot)
                                page.route(endpoint,late)
                                button.click()
                                expect(button).to_be_disabled()
                                expect(result).to_be_empty()
                                self.assertTrue(all(url.endswith("/ai-readback") for url,_ in requests))
                                # Separate UI contract fixture for the new historical dossier.
                                # The API's real SQLite reconstruction is covered by admission QA.
                                page.unroute(endpoint)
                                historical_fixture=True
                                select(a)
                                def probe(stamp,ok):
                                    return {"observed_at":stamp,"successes":5 if ok else 0,"total":5,
                                            "samples":[{"status":"SUCCESS" if ok else "UNAVAILABLE","elapsed_ns":1000000} for _ in range(5)]}
                                dossier={"classification":"SYNTHETIC_GAMMA_ENTERPRISE_PROXY_HISTORY","run_id":a,"incident_id":ia,
                                    "comparison_run_id":"RUN-"+"C"*16,"incident_type":kind,
                                    "target_id":"a"*32,"review_id":"EPAI-"+"b"*32,"admission_id":"LAB-"+"c"*32,
                                    "diagnostic":{"state":"OBSERVATION_SUPPORTED","root_cause":"UNKNOWN",
                                        "invocations":[{"role":role,"model":model,"prompt_version":"E33_V2","status":"VALIDATED",
                                            "latency_ms":2500,"request_count":1,"retry_count":0,"total_tokens":15}
                                            for role,model in (("ANALYST","qwen2.5:0.5b-instruct"),("CRITIC","qwen2.5:7b-instruct"))]},
                                    "admission":{"consumed_at":"2026-01-01T10:00:02Z","sha256":"d"*64},
                                    "intervention":{"action":action,"status":"FIXTURE_ACTION_COMPLETED",
                                        "completed_at":"2026-01-01T10:00:03Z","sha256":"e"*64},
                                    "verify":{"verdict":"RECOVERED","sha256":"f"*64,"measurements":{
                                        "baseline":probe("2026-01-01T10:00:00Z",True),"incident":probe("2026-01-01T10:00:01Z",False),
                                        "after":probe("2026-01-01T10:00:04Z",True)}},
                                    "original_evidence":ctx[1]["evidence"],
                                    "comparison_evidence":[{"evidence_id":"EVD-"+format(i+900,"016X"),"payload_hash":"a"*64} for i in range(3)],
                                    "comparison_sha256":"b"*64,"dossier_sha256":"c"*64,"historical_only":True,
                                    "operational_decision":"DENY",**{k:False for k in ("inference_performed","live_freshness_attested",
                                        "worker_action_verified","learn_eligible","causality_established","action_authorized","production_authorized")}}
                                history_endpoint="**/api/v1/enterprise-proxy/history"
                                history_button=page.locator("#overview-enterprise-history-read")
                                history_state=page.locator("#overview-enterprise-history-state")
                                history_result=page.locator("#overview-enterprise-history-result")
                                expect(history_button).to_be_enabled()
                                outcome=page.locator("#overview-measured-outcome")
                                expect(outcome).to_have_text("NOT_READ")
                                self.assertLessEqual(page.locator(".gamma-queue-scroll").evaluate("el => el.clientHeight"),132)
                                for version,recovered,retry in (("E33_V2",True,0),("E33_V2",False,0),("E33_V4",True,0),("E33_V4",True,1),("E33_V4",False,1)):
                                    body=deepcopy(dossier)
                                    for call in body["diagnostic"]["invocations"]:
                                        call["prompt_version"]=version
                                    body["diagnostic"]["invocations"][1].update(request_count=1+retry,retry_count=retry)
                                    if not recovered:
                                        body["verify"]["verdict"]="NOT_RECOVERED"
                                        body["verify"]["measurements"]["after"]=probe("2026-01-01T10:00:04Z",False)
                                    page.route(history_endpoint,lambda route:route.fulfill(json=body))
                                    history_button.click()
                                    expect(history_state).to_contain_text("Verified historical dossier / DENY")
                                    expect(history_result).to_contain_text(body["verify"]["verdict"])
                                    expect(outcome).to_have_text(body["verify"]["verdict"])
                                    expect(page.locator("#overview-core-status")).to_have_text("CREATED")
                                    expect(history_result).to_contain_text("4 original + 3 comparison Evidence")
                                    expect(history_result.locator(".gamma-history-probe")).to_have_count(15)
                                    expect(history_result.locator('.gamma-history-probe[data-success="true"]')).to_have_count(10 if recovered else 5)
                                    self.assertEqual(requests[-1][1],{"run_id":a})
                                    if target:
                                        page.locator("#overview-enterprise-history-panel").screenshot(path=str(Path(target)/f"enterprise-dossier-{'recovered' if recovered else 'not-recovered'}-{width}x{height}.png"))
                                    page.unroute(history_endpoint)
                                memory_endpoint="**/api/v1/resolution-memory?*"
                                memory_state=page.locator("#overview-memory-state")
                                memory_result=page.locator("#overview-memory-cases")
                                reference={"classification":"SYNTHETIC_MEASURED_RESOLUTION_REFERENCE",
                                    "reference_profile":"ENTERPRISE_PROXY_HISTORICAL_ONLY_V1",
                                    "case_id":"LEARN-"+"a"*64,"source_run_id":a,"comparison_run_id":dossier["comparison_run_id"],
                                    "incident_type":dossier["incident_type"],"scope":scope,
                                    "measurement_classification":measurement,"action":dossier["intervention"]["action"],
                                    "review_id":dossier["review_id"],"root_cause":"UNKNOWN","outcome":"RECOVERED",
                                    "historical_only":True,"recurrence_advice_only":True,
                                    "operational_decision":"DENY","original_evidence":dossier["original_evidence"],
                                    "comparison_evidence":dossier["comparison_evidence"],
                                    "measurements":{p:{"observed_at":v["observed_at"],"samples":v["samples"]} for p,v in dossier["verify"]["measurements"].items()},
                                    **{k:False for k in ("worker_identity_attested","observed_evidence","action_authorized","production_authorized","causality_established")},
                                    **{k:"b"*64 for k in ("plan_sha256","review_receipt_sha256","action_receipt_sha256","policy_readback_sha256","verification_sha256","comparison_sha256","temporal_history_sha256","temporal_proof_sha256")}}
                                def memory_response(entries):
                                    return {"classification":"SYNTHETIC_MEASURED_RESOLUTION_CATALOG","run_id":a,
                                            "production_authorized":False,"operational_decision":"DENY","observed_evidence":False,
                                            "state":"REFERENCES_ONLY" if entries else "NO_LOCAL_REFERENCE",
                                            "cases":[{"case":c,"case_sha256":"c"*64} for c in entries]}
                                page.locator('.gamma-journey [data-ux="4"]').click()
                                kpis=page.locator(".gamma-studio-context .overview-kpis")
                                expect(kpis).to_be_hidden()
                                expect(page.locator("section[aria-label='Measured resolution memory']")).to_be_visible()
                                for entries in ([reference],[]):
                                    page.route(memory_endpoint,lambda route:route.fulfill(json=memory_response(entries)))
                                    page.locator("#overview-memory-read").click()
                                    expect(memory_state).to_contain_text("1 local historical reference" if entries else "No local measured resolution reference")
                                    if entries:expect(memory_result).to_contain_text("5/5 → 0/5 → 5/5")
                                    else:expect(memory_result).to_be_empty()
                                    page.unroute(memory_endpoint)
                                for field,value in (("worker_identity_attested",True),("recurrence_advice_only",False),("scope","foreign"),("scope","NODE-CI-ENT-NET-PAR" if kind=="VCENTER_API_DOWN" else "NODE-CI-ENT-ESXI-PAR"),("comparison_run_id",a)):
                                    invalid=deepcopy(reference);invalid[field]=value
                                    page.route(memory_endpoint,lambda route:route.fulfill(json=memory_response([invalid])))
                                    page.locator("#overview-memory-read").click()
                                    expect(memory_state).to_have_text("Memory unavailable / DENY")
                                    expect(memory_result).to_be_empty()
                                    page.unroute(memory_endpoint)
                                page.locator('.gamma-journey [data-ux="1"]').click()
                                expect(kpis).to_be_visible()
                                expect(page.locator("#overview-identity")).to_contain_text(a)
                                expect(outcome).to_have_text("NOT_RECOVERED")
                                expect(history_state).to_contain_text("Verified historical dossier / DENY")
                                kpis.scroll_into_view_if_needed()
                                for field,value in (("run_id",b),("action_authorized",True),("learn_eligible",True),("comparison_run_id",a)):
                                    bad=deepcopy(dossier);bad[field]=value
                                    page.route(history_endpoint,lambda route:route.fulfill(json=bad))
                                    history_button.click()
                                    expect(history_state).to_contain_text("UNKNOWN / DENY")
                                    expect(history_result).to_be_empty()
                                    expect(outcome).to_have_text("NOT_READ")
                                    page.unroute(history_endpoint)
                                for version,request_count,retry_count in (("E33_V2",2,1),("E33_V4",2,0),("E33_V4",3,2),("E33_V9",1,0)):
                                    bad=deepcopy(dossier)
                                    for call in bad["diagnostic"]["invocations"]:
                                        call.update(prompt_version=version,request_count=request_count,retry_count=retry_count)
                                    page.route(history_endpoint,lambda route:route.fulfill(json=bad))
                                    history_button.click()
                                    expect(history_state).to_contain_text("UNKNOWN / DENY")
                                    expect(history_result).to_be_empty()
                                    expect(outcome).to_have_text("NOT_READ")
                                    page.unroute(history_endpoint)
                                bad=deepcopy(dossier);bad["verify"]["verdict"]="NOT_RECOVERED"
                                page.route(history_endpoint,lambda route:route.fulfill(json=bad))
                                history_button.click()
                                expect(history_state).to_contain_text("UNKNOWN / DENY")
                                expect(history_result).to_be_empty()
                                page.unroute(history_endpoint)
                                pending=[]
                                page.route(history_endpoint,lambda route:pending.append(route))
                                with page.expect_request(history_endpoint):
                                    history_button.click()
                                expect(history_button).to_be_disabled()
                                page.locator('.gamma-journey [data-ux="0"]').click()
                                page.locator("#overview-persisted").select_option(b)
                                expect(page.locator("#overview-persisted")).to_have_value(b)
                                self.assertEqual(len(pending),1)
                                with page.expect_response(history_endpoint) as late:
                                    pending[0].fulfill(json=dossier)
                                self.assertEqual(late.value.status,200)
                                self.assertEqual(late.value.json(), dossier)
                                page.evaluate("() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))")
                                expect(history_button).to_be_disabled()
                                expect(history_result).to_be_empty()
                                expect(outcome).to_have_text("NOT_READ")
                                page.unroute(history_endpoint)
                                page.close()
                        finally:browser.close()
                        calls.assert_not_called()
                finally:http.shutdown();t.join(2)


if __name__=="__main__":
    unittest.main()
