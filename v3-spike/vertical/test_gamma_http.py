import threading
import unittest
from unittest.mock import patch
from http_demo import server

class VerifyReceiptComparisonTests(unittest.TestCase):
    def test_only_evidence_order_is_ignored(self):
        from copy import deepcopy
        from e17_readback import canonical_verification
        refs=[{"evidence_id":"EVD-"+"A"*16,"payload_hash":"a"*64},
              {"evidence_id":"EVD-"+"B"*16,"payload_hash":"b"*64}]
        report={"original_evidence":deepcopy(refs),
                "comparison_evidence":[{"evidence_id":"EVD-"+"C"*16,"payload_hash":"c"*64},
                                       {"evidence_id":"EVD-"+"D"*16,"payload_hash":"d"*64}],
                "status":"RECOVERED","production_authorized":False,
                "measurements":{"recovery_ms":10.5,"within_baseline_tolerance":True},
                "action_receipt_sha256":"e"*64}
        permuted=deepcopy(report)
        for key in ("original_evidence","comparison_evidence"):
            permuted[key].reverse()
        self.assertEqual(canonical_verification(report),canonical_verification(permuted))
        self.assertNotEqual(report,permuted)
        for path,value in ((("status",),"NOT_RECOVERED"),
                           (("production_authorized",),0),
                           (("measurements","recovery_ms"),10.6),
                           (("measurements","within_baseline_tolerance"),1),
                           (("action_receipt_sha256",),"f"*64),
                           (("original_evidence",0,"payload_hash"),"f"*64),
                           (("comparison_evidence",0,"evidence_id"),"EVD-"+"E"*16)):
            changed=deepcopy(report)
            parent=changed
            for key in path[:-1]:
                parent=parent[key]
            parent[path[-1]]=value
            with self.subTest(path=path):
                self.assertNotEqual(canonical_verification(report),canonical_verification(changed))
        for bad in ([],[refs[0],refs[0]],[dict(refs[0],extra=True)],
                    [dict(refs[0],payload_hash="invalid")]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                canonical_verification(dict(report,original_evidence=bad))


class GammaHttpTests(unittest.TestCase):
    def test_dependency_archive_desktop_readback_and_selection_fence(self):
        from copy import deepcopy
        from playwright.sync_api import sync_playwright,expect
        from copilot_context import answer
        from lab_service_dependency_fixtures import campaign
        from test_dependency_verify_readback import context as archive_context
        from recovery_verify import verify_component_archive
        import os
        from pathlib import Path
        core,details=archive_context(campaign("CACHE_CONNECTION_FAILURE"))
        a=core["run"]["run_id"];ia=core["run"]["incident_id"]
        b="RUN-"+"B"*16;ib="INC-CI-INGEST-"+"b"*32
        proof=verify_component_archive(lambda _:deepcopy((core,details)),a)
        from ai_invocation_ledger import InvocationLedger
        from test_dependency_ai_review import A,C,fake
        from unittest.mock import patch
        import tempfile
        with tempfile.TemporaryDirectory() as root:
            with patch("dependency_ai_review.call",side_effect=fake):
                ai=InvocationLedger(root).execute_dependency(lambda _:deepcopy((core,details)),a,A,C)
        def context(rid,iid):
            c={"classification":"SYNTHETIC_CANONICAL_RUN","production_authorized":False,
               "tenant_acl_qualified":False,"policy":"DENY","rca":"UNKNOWN",
               "run":{"run_id":rid,"incident_id":iid,"mode":"DEMO","status":"CREATED"}}
            d={"classification":"SYNTHETIC_LAB_CONTEXT","run_id":rid,"production_authorized":False,
               "tenant_acl_qualified":False,"policy":"DENY","rca":"UNKNOWN",
               "affected":[{"node_id":"NODE-CI-ROOT","depth":0}],"evidence":details["evidence"]}
            return {"core":c,"context":d,"copilot":answer(c,d),"binding":"VERIFIED_DYNAMIC_LAB_NODE","production_authorized":False}
        catalog={"production_authorized":False,"operational_decision":"DENY","classification":"SYNTHETIC_GAMMA_INCIDENT_CATALOG",
                 "tenant_acl_qualified":False,"bounded":True,"limit":50,"truncated":False,
                 "items":[{"run_id":rid,"incident_id":iid,"mode":"DEMO","status":"CREATED","severity":"P2",
                           "created_at":"2026-01-01T10:00:00Z"} for rid,iid in ((a,ia),(b,ib))]}
        with server() as http:
            thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
            try:
                with sync_playwright() as pw:
                    browser=pw.chromium.launch(headless=True)
                    try:
                        page=browser.new_page(viewport={"width":1600,"height":1000})
                        page.route("**/api/v1/incident-catalog",lambda r:r.fulfill(json=catalog))
                        page.route("**/api/v1/incident-context/dynamic?*",lambda r:r.fulfill(json=context(a,ia) if a in r.request.url else context(b,ib)))
                        page.route("**/api/v1/component-verification?*",lambda r:r.fulfill(json=proof))
                        requests=[]
                        def ai_route(r):
                            requests.append((r.request.url,r.request.post_data_json))
                            r.fulfill(json=ai)
                        page.route("**/api/v1/dependency/ai-*",ai_route)
                        page.goto("http://127.0.0.1:%d/"%http.server_port)
                        page.locator("#overview-persisted-refresh").click()
                        expect(page.locator("#overview-persisted-status")).to_contain_text("2 persisted DEMO runs")
                        def select(rid):
                            page.locator('.gamma-journey button[data-ux="0"]').click()
                            page.locator("#overview-persisted").select_option(rid)
                            page.locator("#overview-persisted-open").click()
                            expect(page.locator("#overview-component-read")).to_be_enabled()
                        select(a)
                        page.locator('.gamma-journey button[data-ux="3"]').click()
                        page.locator("#overview-component-read").click()
                        expect(page.locator("#overview-component-state")).to_contain_text("Verified component archive / DENY")
                        expect(page.locator("#overview-component-result")).to_contain_text("5/5 → 0/5 → 5/5")
                        expect(page.locator("#overview-component-result")).to_contain_text("Worker not verified")
                        expect(page.locator("#overview-dependency-ai")).to_be_enabled()
                        expect(page.locator("#overview-dependency-replay")).to_be_enabled()
                        self.assertEqual(requests,[])
                        page.locator("#overview-dependency-replay").click()
                        expect(page.locator("#overview-dependency-state")).to_contain_text("Persisted advisory review / DENY")
                        self.assertTrue(requests[-1][0].endswith("/ai-readback"))
                        self.assertEqual(requests[-1][1],{"run_id":a})
                        page.locator("#overview-dependency-ai").click()
                        expect(page.locator("#overview-dependency-state")).to_contain_text("Persisted advisory review / DENY")
                        expect(page.locator("#overview-dependency-result")).to_contain_text("OBSERVATION_SUPPORTED")
                        expect(page.locator("#overview-dependency-result")).to_contain_text("Root cause UNKNOWN")
                        self.assertEqual(requests[-1][1],{"run_id":a})
                        page.locator("#overview-dependency-replay").click()
                        expect(page.locator("#overview-dependency-state")).to_contain_text("Persisted advisory review / DENY")
                        self.assertEqual(requests[-1][1],{"run_id":a,"review_id":ai["review_id"]})
                        target=os.environ.get("GAMMA_MODELED_SCREENSHOTS")
                        if target:
                            Path(target).mkdir(parents=True,exist_ok=True)
                            page.locator("#overview-component-panel").screenshot(path=str(Path(target)/"dependency-archive-desktop.png"))
                        page.locator('.gamma-journey button[data-ux="0"]').click()
                        page.locator("#overview-persisted").select_option(b)
                        expect(page.locator("#overview-component-result")).to_be_empty()
                        expect(page.locator("#overview-dependency-result")).to_be_empty()
                        expect(page.locator("#overview-dependency-ai")).to_be_disabled()
                        expect(page.locator("#overview-dependency-replay")).to_be_disabled()
                        expect(page.locator("#overview-component-read")).to_be_disabled()
                        page.locator("#overview-persisted-open").click()
                        expect(page.locator("#overview-component-read")).to_be_enabled()
                        page.locator('.gamma-journey button[data-ux="3"]').click()
                        page.locator("#overview-component-read").click()
                        expect(page.locator("#overview-component-state")).to_contain_text("UNKNOWN / DENY")
                        expect(page.locator("#overview-component-result")).to_be_empty()
                        select(a)
                        page.locator('.gamma-journey button[data-ux="3"]').click()
                        page.locator("#overview-component-read").click()
                        expect(page.locator("#overview-dependency-replay")).to_be_enabled()
                        page.locator("#overview-dependency-replay").click()
                        expect(page.locator("#overview-dependency-state")).to_contain_text("Persisted advisory review / DENY")
                        self.assertEqual(requests[-1][1],{"run_id":a})
                        for field,value in (("worker_action_verified",True),("learn_eligible",True),("component_verdict","NOT_RECOVERED")):
                            bad=deepcopy(proof);bad[field]=value
                            page.unroute("**/api/v1/component-verification?*")
                            page.route("**/api/v1/component-verification?*",lambda r:r.fulfill(json=bad))
                            page.locator("#overview-component-read").click()
                            expect(page.locator("#overview-component-state")).to_contain_text("UNKNOWN / DENY")
                            expect(page.locator("#overview-component-result")).to_be_empty()
                    finally:browser.close()
            finally:http.shutdown();thread.join(5)

    def test_enterprise_discovery_versioned_scenario_links(self):
        import os
        from pathlib import Path
        from copy import deepcopy
        from test_enterprise_datacenter_scenarios import graph
        from playwright.sync_api import sync_playwright,expect
        g=graph()
        raw={"nodes":list(g.nodes.values()),"edges":[{"source_id":a,"target_id":b,"relation_type":r} for a,b,r in g.edges]}
        with server(core_config=(18001,"unused","unused"),context_config=(18101,18102,"NODE-CI-ROOT","unused")) as http,patch("http_demo.get",return_value=raw):
            thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
            try:
                with sync_playwright() as pw:
                    browser=pw.chromium.launch(headless=True)
                    try:
                        page=browser.new_page(viewport={"width":1920,"height":1080})
                        base="http://127.0.0.1:%d"%http.server_port
                        response=page.request.get(base+"/api/v1/enterprise-discovery")
                        self.assertEqual(response.status,200)
                        data=response.json()
                        self.assertEqual(len(data["items"]),72)
                        page.goto(base+"/")
                        expect(page.locator("#enterprise-discovery")).to_be_hidden()
                        page.get_by_role("navigation",name="Espace opérateur",exact=True).get_by_role("link",name="Scénarios LAB",exact=True).click()
                        expect(page.locator("#enterprise-discovery")).to_be_visible()
                        page.goto(base+"/")
                        expect(page.locator("#enterprise-discovery")).to_be_hidden()
                        page.get_by_role("link",name="Choisir un scénario multidomaine",exact=True).click()
                        expect(page.locator("#enterprise-discovery")).to_be_visible()
                        page.locator("#discovery-load").click()
                        expect(page.locator("#discovery-status")).to_contain_text("72 reference types")
                        expect(page.locator("#discovery-coverage")).to_contain_text("24/24 modeled scenario links")
                        expect(page.locator("#discovery-rows tr")).to_have_count(72)
                        expect(page.locator("#novashop-rows tr")).to_have_count(10)
                        page.locator("#novashop-resource").select_option("novashop-s3")
                        expect(page.locator("#novashop-rows tr")).to_have_count(3)
                        expect(page.locator("#novashop-rows")).to_contain_text("NovaShop images")
                        expect(page.locator("#novashop-rows")).not_to_contain_text("NovaShop commandes")
                        expect(page.locator("#novashop-status")).to_contain_text("UNKNOWN / DENY")
                        page.locator("#discovery-mapped-only").check()
                        mapped_rows=page.locator("#discovery-rows tr")
                        expect(mapped_rows.first).to_be_visible()
                        self.assertLess(mapped_rows.count(),72)
                        self.assertEqual(mapped_rows.filter(has_text="No mapped scenario").count(),0)
                        page.locator("#discovery-mapped-only").uncheck()
                        expect(mapped_rows).to_have_count(72)
                        page.locator("#discovery-domain").select_option("cache")
                        expect(page.locator("#discovery-rows tr")).to_have_count(2)
                        expect(page.locator("#discovery-rows")).to_contain_text("ENTERPRISE_EXPANDED_V2 / CACHE_EVICTION")
                        page.get_by_role("button",name="Open modeled Twin scenario CACHE_EVICTION",exact=True).click()
                        expect(page.locator("#inventory-root")).to_have_value("NODE-CI-ENT-CACHE-PAY")
                        expect(page.locator("#inventory-graph")).to_contain_text("Payments Redis cache")
                        expect(page.locator("#inventory-impact")).to_be_enabled()
                        page.locator("#discovery-domain").select_option("virtualization")
                        expect(page.locator("#discovery-rows")).to_contain_text("ENTERPRISE_DATACENTER_V3 / ESXI_HOST_DOWN")
                        page.get_by_role("button",name="Open modeled Twin asset NODE-CI-ENT-ESXI-PAR",exact=True).click()
                        expect(page.locator("#inventory-root")).to_have_value("NODE-CI-ENT-ESXI-PAR")
                        expect(page.locator("#inventory-graph")).to_contain_text("Paris ESXi host")
                        expect(page.locator("#inventory-impact")).to_be_enabled()
                        from enterprise_datacenter_scenarios import batch
                        from enterprise_clock import model
                        from ingestion_demo import ingest
                        rid="RUN-"+"A"*16
                        iid="INC-CI-INGEST-"+"a"*32
                        records=batch("ESXI_HOST_DOWN",7,model(7)["simulated_at"])
                        core={"classification":"SYNTHETIC_CANONICAL_RUN","production_authorized":False,"policy":"DENY","rca":"UNKNOWN","run":{"run_id":rid,"incident_id":iid,"mode":"DEMO","status":"CREATED"}}
                        refs=[{"evidence_id":"EVD-"+format(i,"016X"),"payload_hash":"a"*64} for i in range(1,5)]
                        with patch("http_demo.create_and_persist",return_value={"core":core,"stored_evidence":refs,"correlation":ingest(records),"production_authorized":False}) as publish:
                            page.locator("#discovery-tick").fill("7")
                            page.get_by_role("button",name="Create modeled incident ESXI_HOST_DOWN",exact=True).click()
                            expect(page.locator("#dynamic-result")).to_contain_text(rid)
                            expect(page.locator("#dynamic-result")).to_contain_text("MODEL_GENERATED")
                            expect(page.locator("#load-enterprise")).to_be_enabled()
                            self.assertEqual(publish.call_args.args[0],records)
                            self.assertEqual(publish.call_count,1)
                            response=page.request.post(base+"/api/v1/ingest/create",data={"campaign":"ENTERPRISE_DATACENTER_V3","scenario_id":"UNREGISTERED","tick":7},headers={"Origin":base,"Content-Type":"application/json"})
                            self.assertFalse(response.ok)
                            self.assertEqual(publish.call_count,1)
                        target=os.environ.get("GAMMA_MODELED_SCREENSHOTS")
                        if target:
                            Path(target).mkdir(parents=True,exist_ok=True)
                            page.locator("#enterprise-discovery").screenshot(path=str(Path(target)/"discovery-datacenter-desktop.png"))
                            page.locator("#novashop-discovery").screenshot(path=str(Path(target)/"novashop-discovery-desktop.png"))
                        bad=deepcopy(data)
                        bad["scenario_links_by_campaign"]["ENTERPRISE_DATACENTER_V3"][0]["action_authorized"]=True
                        page.route("**/api/v1/enterprise-discovery",lambda route:route.fulfill(json=bad))
                        page.locator("#discovery-load").click()
                        expect(page.locator("#discovery-status")).to_contain_text("UNKNOWN / DENY")
                        expect(page.locator("#discovery-rows")).to_be_empty()
                        expect(page.locator("#discovery-domain")).to_be_disabled()
                        expect(page.locator("#discovery-mapped-only")).to_be_disabled()
                        expect(page.locator("#novashop-rows")).to_be_empty()
                        expect(page.locator("#novashop-resource")).to_be_disabled()
                        expect(page.locator("#discovery-coverage")).to_contain_text("No verified scenario links")
                    finally:browser.close()
            finally:http.shutdown();thread.join(5)

    def test_modeled_twin_observation_review_desktop(self):
        import os,tempfile
        from pathlib import Path
        from enterprise_clock import EnterpriseClock
        from enterprise_parametric import EXPANDED_PROFILE
        from test_enterprise_datacenter_scenarios import graph
        from test_dual_model_advisory import provider
        from poc_real_modeled_twin import publish_fixture
        from playwright.sync_api import sync_playwright,expect
        g=graph()
        raw={"nodes":list(g.nodes.values()),"edges":[{"source_id":a,"target_id":b,"relation_type":r} for a,b,r in g.edges]}
        with tempfile.TemporaryDirectory() as root:
            clock=EnterpriseClock(root)
            clock.configure_parametric({"seed":42,"horizon":32,"frequency_pct":100,"min_duration":1,"max_duration":5,"max_users":5,"catalog_profile":EXPANDED_PROFILE},g)
            for tick in range(1,17):clock.advance(tick,publish_fixture)
            tick=next(i for i in range(1,17) if clock.parametric_correlation(g,through_tick=i)["detection_review"]["counts"]["UNCORROBORATED_ALERT"])
            with provider("fixture-a","ANALYST") as (a,ar),provider("fixture-c","CRITIC") as (c,cr):
                with server(core_config=(18001,"unused","unused"),context_config=(18101,18102,"NODE-CI-ROOT","unused"),enterprise_clock=clock,ai_providers={"analyst":a,"critic":c}) as http,patch("http_demo.get",return_value=raw):
                    thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
                    try:
                        with sync_playwright() as pw:
                            browser=pw.chromium.launch(headless=True)
                            try:
                                page=browser.new_page(viewport={"width":1440,"height":1000})
                                page.goto("http://127.0.0.1:%d/"%http.server_port)
                                expect(page.locator("#modeled-review")).to_be_disabled()
                                page.locator("header details > summary").click()
                                page.locator("#modeled-tick").fill(str(tick))
                                page.locator("#modeled-read").click()
                                expect(page.locator("#modeled-state")).to_contain_text("observations loaded")
                                expect(page.locator("#modeled-review")).to_be_enabled()
                                expect(page.locator("#modeled-rows")).to_contain_text("UNCORROBORATED_ALERT")
                                page.locator("#modeled-review").click()
                                expect(page.locator("#modeled-state")).to_contain_text("MODELED_ALERT_REVIEWED / persisted receipt verified")
                                expect(page.locator("#modeled-ai")).to_contain_text("fixture-a")
                                expect(page.locator("#modeled-ai")).to_contain_text("fixture-c")
                                page.locator("#modeled-replay").click()
                                expect(page.locator("#modeled-state")).to_contain_text("persisted receipt verified")
                                self.assertEqual((len(ar),len(cr)),(1,1))
                                target=os.environ.get("GAMMA_MODELED_SCREENSHOTS")
                                if target:
                                    Path(target).mkdir(parents=True,exist_ok=True)
                                    page.locator("#modeled-ops").screenshot(path=str(Path(target)/"modeled-review-desktop.png"))
                                legacy_tick=next(i for i in range(1,17) if any(a["sample_status"]=="ABSENT_IN_WINDOW" for a in clock.parametric_correlation(g,through_tick=i,legacy_review=True)["review"]["assessments"]))
                                page.locator("#modeled-tick").fill(str(legacy_tick))
                                page.locator("#modeled-read").click()
                                expect(page.locator("#legacy-cmdb-read")).to_be_enabled()
                                page.locator("#legacy-cmdb-read").click()
                                expect(page.locator("#legacy-cmdb-state")).to_contain_text("CMDB references only / UNKNOWN / DENY")
                                expect(page.locator("#legacy-cmdb-rows details")).to_have_count(6)
                                expect(page.locator("#legacy-cmdb-rows summary").filter(has_text="ABSENT_IN_WINDOW").first).to_be_visible()
                                expect(page.locator("#legacy-cmdb-rows details").first).to_be_visible()
                                page.locator("#legacy-cmdb-rows summary").first.click()
                                expect(page.locator("#legacy-cmdb-rows")).to_contain_text("observed subject UNKNOWN")
                                if target:
                                    page.locator("#legacy-cmdb").screenshot(path=str(Path(target)/"legacy-cmdb-desktop.png"))
                                bad=clock.parametric_correlation(g,through_tick=legacy_tick,legacy_review=True)
                                bad["canonical_projection_sha256"]="0"*64
                                page.route("**/api/v1/enterprise-parametric/legacy-review?*",lambda route:route.fulfill(json=bad))
                                page.locator("#legacy-cmdb-read").click()
                                expect(page.locator("#legacy-cmdb-state")).to_contain_text("unavailable or unverified")
                                expect(page.locator("#legacy-cmdb-rows")).to_be_empty()
                                page.unroute("**/api/v1/enterprise-parametric/legacy-review?*")
                                page.locator("#modeled-lookback").fill("3")
                                expect(page.locator("#legacy-cmdb-read")).to_be_disabled()
                                expect(page.locator("#legacy-cmdb-rows")).to_be_empty()
                                expect(page.locator("#modeled-ai")).to_be_empty()
                                expect(page.locator("#modeled-review")).to_be_disabled()
                                expect(page.locator("#modeled-replay")).to_be_disabled()
                                expect(page.locator("#modeled-state")).to_contain_text("window changed")
                            finally:browser.close()
                    finally:http.shutdown();thread.join(5)

    def test_modeled_coverage_partial_and_invalid_readback(self):
        from playwright.sync_api import sync_playwright,expect
        projection={"classification":"SYNTHETIC_MODELED_OBSERVATION_CORRELATION",
            "production_authorized":False,"action_authorized":False,"operational_decision":"DENY",
            "causality_established":False,"incidents_created":False,"through_tick":4,"lookback_ticks":4,
            "projection_sha256":"a"*64,"signals":[],
            "unsupported":[{"resource":"NODE-CI-ENT-PC-FIN-01","metric":"device_error_count","tick":4},
                           {"resource":"NODE-CI-ROOT","metric":"http_error_rate","tick":4},
                           {"resource":"NODE-CI-ROOT","metric":"http_error_rate","tick":3}],
            "detection_review":{"production_authorized":False,"action_authorized":False,
                "root_cause":"UNKNOWN","through_tick":4,"series_count":0,"assessments":[],
                "counts":dict.fromkeys(("UNCORROBORATED_ALERT","BELOW_REVIEW_THRESHOLD",
                    "WITHIN_REVIEW_RANGE","CONFLICTING_SAMPLES","NO_CURRENT_SAMPLE"),0)}}
        with server() as http:
            thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
            try:
                with sync_playwright() as pw:
                    browser=pw.chromium.launch(headless=True)
                    try:
                        page=browser.new_page(viewport={"width":1440,"height":900})
                        page.route("**/api/v1/enterprise-parametric/correlation?*",lambda r:r.fulfill(json=projection))
                        page.goto("http://127.0.0.1:%d/"%http.server_port)
                        page.locator("header details > summary").click()
                        page.locator("#modeled-tick").fill("4")
                        page.locator("#modeled-read").click()
                        expect(page.locator("#modeled-coverage-state")).to_contain_text("PARTIAL COVERAGE / UNKNOWN")
                        expect(page.locator("#modeled-coverage-state")).to_contain_text("No global recovery established")
                        expect(page.locator("#modeled-unsupported-metrics")).to_contain_text("http_error_rate — 2")
                        expect(page.locator("#modeled-kpis")).to_contain_text("Unsupported observations")
                        expect(page.locator("#modeled-review")).to_be_disabled()
                        expect(page.locator("#modeled-replay")).to_be_disabled()
                        page.locator("#modeled-lookback").fill("3")
                        expect(page.locator("#modeled-coverage")).to_be_hidden()
                        expect(page.locator("#modeled-unsupported-metrics")).to_be_empty()
                        page.locator("#modeled-lookback").fill("4")
                        projection["unsupported"][0]["tick"]=5
                        page.locator("#modeled-read").click()
                        expect(page.locator("#modeled-state")).to_contain_text("unavailable or unverified")
                        expect(page.locator("#modeled-coverage")).to_be_hidden()
                        expect(page.locator("#modeled-review")).to_be_disabled()
                        projection["unsupported"]=[]
                        page.locator("#modeled-read").click()
                        expect(page.locator("#modeled-coverage-state")).to_contain_text("No unsupported observations reported")
                        expect(page.locator("#modeled-coverage-state")).to_contain_text("No global recovery established")
                        expect(page.locator("#modeled-review")).to_be_disabled()
                    finally:browser.close()
            finally:http.shutdown();thread.join(5)

    def test_walkthrough_keyboard_focus(self):
        from playwright.sync_api import sync_playwright, expect
        targets = ["dynamic-ingestion", "enterprise-workbench",
                   "incident-context", "enterprise-inventory",
                   "dynamic-ingestion", "e17-recovery"]
        with server() as http:
            worker = threading.Thread(target=http.serve_forever, daemon=True)
            worker.start()
            try:
                with sync_playwright() as pw:
                    browser = pw.chromium.launch(headless=True)
                    try:
                        for width,height in ((390,800),(1280,800),(1366,768),(1440,900),(1600,1000),(1920,1080)):
                            with self.subTest(width=width,height=height):
                                page = browser.new_page(viewport={"width": width, "height": height})
                                try:
                                    page.goto("http://127.0.0.1:%d/" % http.server_port)
                                    page.locator("header details > summary").click()
                                    links = page.get_by_role("navigation", name="Mono-incident demonstration").get_by_role("link")
                                    expect(links).to_have_count(len(targets))
                                    for index, target in enumerate(targets):
                                        link = links.nth(index)
                                        expect(link).to_have_attribute("href", "#" + target)
                                        link.focus()
                                        expect(link).to_be_focused()
                                        page.keyboard.press("Enter")
                                        expect(page.locator("#" + target)).to_be_focused()
                                        expect(page.locator("#dynamic-hitl-approve")).to_be_disabled()
                                        expect(page.locator("#hitl-approve")).to_be_disabled()
                                finally:
                                    page.close()
                    finally:
                        browser.close()
            finally:
                http.shutdown()
                worker.join(5)

    def test_ai_provider_outage_receipt_and_no_automatic_retry(self):
        from playwright.sync_api import sync_playwright, expect
        ids=["RUN-"+"A"*16,"RUN-"+"B"*16]
        review={"classification":"SYNTHETIC_GAMMA_AI_RUNTIME_E27",
                "production_authorized":False,"operational_decision":"DENY",
                "tenant_acl_qualified":False,"review_id":"AI-"+"a"*32,
                "receipt_sha256":"b"*64,"run_ids":ids,
                "assessment":{"classification":"SYNTHETIC_RAG_ADVISORY_E24",
                              "production_authorized":False,"operational_decision":"DENY",
                              "tenant_acl_qualified":False,"root_cause":"UNKNOWN",
                              "confidence":None,"causality_established":False,
                              "model_independence_attested":False,
                              "context_sha256":"c"*64,"rag_sha256":"d"*64,
                              "state":"UNKNOWN","analyst":None,"critic":None,
                              "invocations":[{"role":"ANALYST","status":"UNAVAILABLE_OR_INVALID",
                                              "model":"fixture-analyst","prompt_version":"E25_V4",
                                              "request_bytes":512,"request_count":1,"retry_count":0,
                                              "latency_ms":12.5,"provider_identity_attested":False,
                                              "usage_source":"unavailable","prompt_tokens":None,
                                              "completion_tokens":None,"total_tokens":None,
                                              "cost":None,"ttft_ms":None}],
                              "reference_reviews":{}}}
        telemetry={"classification":"SYNTHETIC_GAMMA_AI_TELEMETRY_E26",
                   "production_authorized":False,"operational_decision":"DENY",
                   "tenant_acl_qualified":False,"run_ids":ids,
                   "reviews":[{"review_id":review["review_id"],
                               "receipt_sha256":review["receipt_sha256"],
                               "context_sha256":review["assessment"]["context_sha256"],
                               "state":"UNKNOWN","run_ids":ids}]}
        calls=[]
        with server() as http:
            worker=threading.Thread(target=http.serve_forever,daemon=True)
            worker.start()
            try:
                with sync_playwright() as pw:
                    browser=pw.chromium.launch(headless=True)
                    try:
                        page=browser.new_page()
                        page.route("**/api/v1/ai-runtime/status",lambda r:r.fulfill(json={
                            "classification":"SYNTHETIC_GAMMA_AI_RUNTIME_STATUS_E27",
                            "enabled":True,"production_authorized":False,
                            "operational_decision":"DENY"}))
                        def review_route(route):
                            calls.append(route.request.post_data_json)
                            if len(calls)==1:
                                route.fulfill(json=review)
                            else:
                                route.fulfill(status=503,body="unavailable")
                        page.route("**/api/v1/enterprise-correlation/ai-review",review_route)
                        page.route("**/api/v1/ai-telemetry",lambda r:r.fulfill(json=telemetry))
                        page.goto("http://127.0.0.1:%d/" % http.server_port)
                        page.locator("header details > summary").click()
                        page.locator("#assessment-runs").fill("\n".join(ids))
                        expect(page.locator("#ai-runtime-review")).to_be_enabled()
                        page.locator("#ai-runtime-review").click()
                        expect(page.locator("#ai-runtime-state")).to_have_text(
                            "Provider unavailable or invalid — review persisted / UNKNOWN / DENY")
                        expect(page.locator("#ai-runtime-result")).to_contain_text("Persisted receipt verified")
                        expect(page.locator("#ai-runtime-result")).to_contain_text("Model: fixture-analyst")
                        expect(page.locator("#ai-runtime-result")).to_contain_text("Tokens IN/OUT/total unavailable / unavailable / unavailable")
                        expect(page.locator("#ai-runtime-measures")).to_be_enabled()
                        expect(page.locator("#ai-runtime-review")).to_be_enabled()
                        self.assertEqual(len(calls),1)
                        self.assertEqual(calls[0]["run_ids"],ids)
                        # A distinct operator action can fail before receipt readback.
                        page.locator("#ai-runtime-review").click()
                        expect(page.locator("#ai-runtime-state")).to_contain_text(
                            "check persisted measures before retrying")
                        expect(page.locator("#ai-runtime-result")).to_have_text("")
                        expect(page.locator("#ai-runtime-measures")).to_be_disabled()
                        expect(page.locator("#ai-runtime-review")).to_be_enabled()
                        self.assertEqual(len(calls),2)
                        expect(page.locator("#dynamic-hitl-approve")).to_be_disabled()
                    finally:
                        browser.close()
            finally:
                http.shutdown()
                worker.join(5)

    def test_connected_gamma(self):
        from playwright.sync_api import sync_playwright, expect
        with server() as http:
            worker = threading.Thread(target=http.serve_forever, daemon=True)
            worker.start()
            try:
                with sync_playwright() as pw:
                    browser = pw.chromium.launch(headless=True)
                    try:
                        page = browser.new_page()
                        page.goto("http://127.0.0.1:%d/" % http.server_port)
                        page.locator("header details > summary").click()
                        page.locator("#load-core").click()
                        expect(page.locator("#core-result")).to_contain_text("UNKNOWN / DENY")
                        http.core_config=(1810,"x"*32,"RUN-01")
                        projection={"classification":"SYNTHETIC_CANONICAL_RUN","production_authorized":False,
                                    "tenant_acl_qualified":False,"policy":"DENY","rca":"UNKNOWN",
                                    "run":{"run_id":"RUN-01","incident_id":"INC-01","mode":"DEMO","status":"CREATED"}}
                        with patch("http_demo.read_run",return_value=projection):
                            page.locator("#load-core").click()
                            expect(page.locator("#core-result")).to_contain_text("INC-01")
                            expect(page.locator("#core-result")).to_contain_text("Policy: DENY")
                        page.locator("#clear").click()
                        expect(page.locator("#core-result")).to_contain_text("not loaded")
                        page.locator("#load-incidents").click()
                        expect(page.locator("#correlated-result")).to_contain_text("2 alerts")
                        expect(page.locator("#correlated-result")).to_contain_text("synthetic-002")
                        expect(page.locator("#correlated-result")).to_contain_text("RCA: UNKNOWN")
                        # Exercise the actual browser-to-HTTP dynamic path with mocked services.
                        run_id="RUN-"+"A"*16
                        incident_id="INC-CI-INGEST-"+"a"*32
                        core={**projection,"run":{"run_id":run_id,"incident_id":incident_id,"mode":"DEMO","status":"CREATED"}}
                        evidence=[{"evidence_id":"E1","payload_hash":"a"*64},{"evidence_id":"E2","payload_hash":"b"*64}]
                        details={"classification":"SYNTHETIC_LAB_CONTEXT","run_id":run_id,"production_authorized":False,
                                 "tenant_acl_qualified":False,"policy":"DENY","rca":"UNKNOWN",
                                 "affected":[{"node_id":"NODE-CI-ROOT","depth":0}],"evidence":evidence}
                        http.context_config=(1814,1815,"NODE-CI-ROOT","INC-CI-FIXTURE")
                        with patch("http_demo.create_and_persist",return_value={"core":core,"stored_evidence":evidence,"production_authorized":False}) as create:
                            page.locator("#create-dynamic").click()
                            expect(page.locator("#dynamic-result")).to_contain_text(run_id)
                            self.assertEqual(create.call_args.args[0][0]["resource"],"NODE-CI-ROOT")
                            self.assertEqual(create.call_args.args[0][1]["observation"]["value"],160)
                        # Ingestion enables inspection, not historical retrieval.
                        page.evaluate("""() => {
                            window.__gammaSearchCalls = 0;
                            const original = window.fetch.bind(window);
                            window.fetch = (url, options) => {
                                if (url === "/api/v1/enterprise-search") window.__gammaSearchCalls++;
                                return original(url, options);
                            };
                        }""")
                        page.locator("#hybrid-query").fill("synthetic latency")
                        page.locator("#hybrid-search").click()
                        expect(page.locator("#hybrid-result")).to_have_text(
                            "UNKNOWN / DENY — verified Workbench context required")
                        self.assertEqual(page.evaluate("window.__gammaSearchCalls"), 0)
                        with patch("http_demo.dynamic_context",return_value=(core,details)) as read:
                            page.locator("#load-dynamic-context").click()
                            expect(page.locator("#context-result")).to_contain_text("Verified dynamic lab binding")
                            expect(page.locator("#context-result")).to_contain_text("Critic evidence: SUPPORTED")
                            expect(page.locator("#overview-twin-levels")).to_contain_text("Profondeur 0")
                            expect(page.locator("#overview-twin-levels")).to_contain_text("NODE-CI-ROOT")
                            self.assertEqual(read.call_args.args[2],run_id)
                        # Exercise the overview Policy/HITL projection with isolated HTTP fixtures.
                        fence={"production_authorized":False,"operational_decision":"DENY","executed_on_host":False}
                        policy={**fence,"policy_decision":"SIMULATE","simulation_only":True}
                        with patch("http_demo.dynamic_context",return_value=(core,details)), patch("http_demo.simulation_decision",return_value=policy):
                            page.locator('.gamma-journey button[data-ux="2"]').click()
                            page.locator("#overview-policy-request").click()
                            expect(page.locator("#overview-policy")).to_contain_text("SIMULATE — no host execution")
                        pending={**fence,"run_id":run_id,"incident_id":incident_id,"decision":"HUMAN_APPROVAL","request_id":"fixture-request"}
                        receipt={**fence,"run_id":run_id,"incident_id":incident_id,"decision":"SIMULATE_ONLY",
                                 "receipt_id":"HITL-"+"a"*32,"receipt_sha256":"b"*64}
                        page.route("**/api/v1/hitl/dynamic/request",lambda route:route.fulfill(json=pending))
                        page.route("**/api/v1/hitl/dynamic/decide",lambda route:route.fulfill(json=receipt))
                        page.locator("#overview-hitl-open").click()
                        page.locator("#dynamic-hitl-request").click()
                        expect(page.locator("#overview-hitl")).to_contain_text("HUMAN_APPROVAL — pending")
                        page.locator("#dynamic-hitl-approve").click()
                        expect(page.locator("#overview-hitl")).to_contain_text("Returned audit receipt")
                        expect(page.locator("#overview-hitl")).to_contain_text(receipt["receipt_sha256"])
                        receipt["incident_id"]="INC-CI-FOREIGN"
                        page.locator("#dynamic-hitl-request").click()
                        page.locator("#dynamic-hitl-approve").click()
                        expect(page.locator("#overview-hitl")).to_have_text("UNKNOWN / DENY")
                        expect(page.locator("#dynamic-hitl-approve")).to_be_disabled()
                        page.unroute("**/api/v1/hitl/dynamic/request")
                        page.unroute("**/api/v1/hitl/dynamic/decide")
                        # Tamper only the browser response: duplicate one citation, omit the other.
                        def duplicate_citation(route):
                            response = route.fetch()
                            payload = response.json()
                            sources = payload["copilot"]["sources"]
                            self.assertEqual(len(sources), 2)
                            payload["copilot"]["sources"] = [sources[0], sources[0]]
                            route.fulfill(response=response, json=payload)
                        pattern = "**/api/v1/incident-context/dynamic?*"
                        page.route(pattern, duplicate_citation)
                        try:
                            with patch("http_demo.dynamic_context",return_value=(core,details)):
                                page.locator("#load-dynamic-context").click()
                                expect(page.locator("#context-result")).to_have_text("UNKNOWN / DENY — context unavailable or unverified")
                        finally:
                            page.unroute(pattern, duplicate_citation)
                        with patch("http_demo.dynamic_context",return_value=({**core,"run":{**core["run"],"run_id":"RUN-"+"B"*16}},dict(details,run_id="RUN-"+"B"*16))):
                            page.locator("#load-dynamic-context").click()
                            expect(page.locator("#context-result")).to_contain_text("UNKNOWN / DENY")
                        # A verified Workbench read permits historical retrieval for this run only.
                        enterprise = {"classification":"SYNTHETIC_ENTERPRISE_CONTEXT_E1",
                                      "run_id":run_id,"incident_id":incident_id,
                                      "production_authorized":False,"operational_decision":"DENY",
                                      "observed_outage_established":False,"causality_established":False,
                                      "potential_exposure":{},"reported_user_ids":[],
                                      "root":"NODE-CI-ROOT",
                                      "timeline":[{"source":"metric:fixture","event_id":"EV2","resource":"NODE-CI-ROOT",
                                                   "evidence_id":"E2","payload_hash":"b"*64},
                                                  {"source":"log:fixture","event_id":"EV1","resource":"NODE-CI-ROOT",
                                                   "evidence_id":"E1","payload_hash":"a"*64,
                                                   "occurred_at":"2026-01-01T10:00:00Z","message":"fixture incident"}],
                                      "document_references":[]}
                        search = {"run_id":run_id,"classification":"SYNTHETIC_HYBRID_RETRIEVAL_E9",
                                  "production_authorized":False,"operational_decision":"DENY",
                                  "llm_inference_performed":False,"citations":[],
                                  "logical_tick":0,"method":"fixture","state":"EMPTY","candidate_count":0}
                        page.route("**/api/v1/enterprise-context?*",lambda route: route.fulfill(json=enterprise))
                        page.route("**/api/v1/enterprise-search",lambda route: route.fulfill(json=search))
                        page.locator("#load-enterprise").click()
                        expect(page.locator("#enterprise-result")).to_contain_text(run_id)
                        expect(page.locator("#timeline-state")).to_contain_text("2 scoped signals")
                        expect(page.locator("#timeline-signals > li").first).to_contain_text("2026-01-01T10:00:00Z")
                        expect(page.locator("#timeline-signals > li").last).to_contain_text("Time unspecified")
                        expect(page.locator("#timeline-signals > li").first).to_contain_text("Evidence E1")
                        page.locator("#hybrid-search").click()
                        expect(page.locator("#hybrid-result")).to_contain_text("Synthetic references — not Evidence")
                        self.assertEqual(page.evaluate("window.__gammaSearchCalls"), 1)
                        # Hold a second response until after clearing the run.
                        page.evaluate("""() => {
                            const original = window.fetch.bind(window);
                            window.fetch = (url, options) => {
                                if (url === "/api/v1/enterprise-search")
                                    return new Promise(resolve => { window.__gammaRelease = resolve; });
                                return original(url, options);
                            };
                        }""")
                        page.locator("#hybrid-search").click()
                        self.assertTrue(page.evaluate("typeof window.__gammaRelease === 'function'"))
                        page.locator("#clear").click()
                        page.evaluate("""async payload => {
                            window.__gammaRelease({ok:true,json:async()=>payload});
                            await Promise.resolve();
                            await Promise.resolve();
                        }""", search)
                        expect(page.locator("#hybrid-result")).to_have_text("UNKNOWN / DENY — selection changed")
                        expect(page.locator("#timeline-signals")).to_have_text("")
                        expect(page.locator("#overview-twin-levels")).to_have_text("")
                        page.locator("#hybrid-search").click()
                        expect(page.locator("#hybrid-result")).to_have_text(
                            "UNKNOWN / DENY — verified Workbench context required")
                        expect(page.locator("#load-dynamic-context")).to_be_disabled()
                        expect(page.locator("#dynamic-result")).to_have_text("UNKNOWN / DENY")
                        page.locator("#http-sim").click()
                        expect(page.locator("#policy-value")).to_contain_text("SIMULATE_ONLY")
                        page.locator("#eligibility").click()
                        expect(page.locator("#decision")).to_contain_text("DENIED")
                    finally:
                        browser.close()
            finally:
                http.shutdown()
                worker.join(5)

    def test_verify_chart_clears_and_rejects_mismatched_comparison(self):
        self._verify_chart(390,800)

    def test_desktop_verify_chart(self):
        for width,height in ((1366,768),(1440,900),(1600,1000),(1920,1080)):
            with self.subTest(width=width,height=height):
                self._verify_chart(width,height)

    def _verify_chart(self,width,height):
        import os
        from pathlib import Path
        from gamma_browser_evidence import BrowserEvidence
        directory=os.environ.get("GAMMA_DESKTOP_COMMAND_CAPTURES") if width!=390 else None
        captures=BrowserEvidence(Path(directory)/f"verify-{width}x{height}",os.environ["GAMMA_CAPTURE_SHA"],"FIXTURE_BROWSER_VERIFY_NOT_REAL_RECOVERY") if directory else None
        from playwright.sync_api import sync_playwright, expect
        original, comparison = "RUN-"+"A"*16, "RUN-"+"B"*16
        receipt_id = "ACT-"+"a"*32
        fence = {"production_authorized":False,"operational_decision":"DENY"}
        payload = {**fence,"classification":"SYNTHETIC_GAMMA_E17_VERIFIED_READBACK",
                   "tenant_acl_qualified":False,"core_business_stages_qualified":False,
                   "worker":{**fence,"classification":"V3_E17_WORKER_RECEIPT_READBACK",
                             "run_id":original,"core_business_stages_qualified":False,
                             "activities_completed":1,"history_events":8,"action_receipt_sha256":"a"*64,
                             "action_receipt":{**fence,"classification":"SYNTHETIC_LAB_ACTION_RECEIPT",
                                 "status":"SIMULATED","executed_on_host":False,"receipt_id":receipt_id,
                                 "completed_at":"2026-01-01T10:00:00+00:00",
                                 "binding":{"run_id":original,"workflow_id":original,
                                            "lab_action":{"action":"RESET_LAB_HTTP_DELAY","resource":"NODE-CI-ROOT"},
                                            "context_sha256":"b"*64,"receipt_sha256":"c"*64}}},
                   "verification":{**fence,"classification":"SYNTHETIC_LAB_VERIFY",
                                   "original_run_id":original,"comparison_run_id":comparison,
                                   "action_receipt_id":receipt_id,"action_receipt_sha256":"a"*64,
                                   "causality_established":False,"status":"RECOVERED",
                                   "original_evidence":[{"evidence_id":"E1","payload_hash":"d"*64}],
                                   "comparison_evidence":[{"evidence_id":"E2","payload_hash":"e"*64}],
                                   "measurements":{**fence,"classification":"MEASURED_LAB_RECOVERY_COMPARISON",
                                                   "causality_established":False,"baseline_ms":40,
                                                   "incident_ms":200,"recovery_ms":45,
                                                   "within_baseline_tolerance":True}}}
        with server() as http:
            worker=threading.Thread(target=http.serve_forever,daemon=True)
            worker.start()
            try:
                with sync_playwright() as pw:
                    browser=pw.chromium.launch(headless=True)
                    try:
                        page=browser.new_page(viewport={"width":width,"height":height})
                        page.route("**/api/v1/e17/recovery?*",lambda route:route.fulfill(json=payload))
                        page.goto("http://127.0.0.1:%d/" % http.server_port)
                        expect(page.locator("#e17-chart")).to_be_hidden()
                        page.locator("header details > summary").click()
                        page.locator("#e17-original").fill(original)
                        catalog={"classification":"SYNTHETIC_GAMMA_INCIDENT_CATALOG","bounded":True,"limit":50,"truncated":False,
                                 "production_authorized":False,"tenant_acl_qualified":False,"operational_decision":"DENY",
                                 "items":[{"run_id":rid,"incident_id":"INC-CI-INGEST-"+hexchar*32,
                                           "mode":"DEMO","status":"CREATED","severity":"P2","created_at":"2026-01-01T10:00:00Z"}
                                          for rid,hexchar in ((original,"a"),(comparison,"b"))]}
                        page.route("**/api/v1/incident-catalog",lambda route:route.fulfill(json=catalog))
                        page.locator("#e17-catalog-read").click()
                        expect(page.locator("#e17-catalog-state")).to_contain_text("1 distinct candidates")
                        expect(page.locator("#e17-catalog-choice option")).to_have_count(2)
                        page.locator("#e17-catalog-choice").select_option(comparison)
                        expect(page.locator("#e17-comparison")).to_have_value(comparison)
                        expect(page.locator("#e17-chart")).to_be_hidden()
                        expect(page.locator("#e17-state")).to_have_text("UNKNOWN / DENY — explicit Verify required")
                        page.locator("#e17-read").click()
                        expect(page.locator("#e17-chart")).to_be_visible()
                        expect(page.locator("#e17-bars")).to_contain_text("Référence40.000 msIncident200.000 msComparaison45.000 ms")
                        expect(page.locator("#e17-bars").get_by_text("200.000 ms", exact=True)).to_be_visible()
                        expect(page.locator(".gamma-verify-deltas > div").filter(has_text="Écart vs incident").locator("dd")).to_have_text("-155.000 ms")
                        expect(page.locator(".gamma-verify-deltas > div").filter(has_text="Évolution relative").locator("dd")).to_have_text("-77.5%")
                        expect(page.locator(".gamma-verify-deltas > div").filter(has_text="Écart vs référence").locator("dd")).to_have_text("+5.000 ms")
                        expect(page.locator("#e17-delta")).to_have_text("Dans la tolérance de référence (verdict serveur).")
                        self.assertEqual(page.locator("#e17-bars [aria-hidden=true] > div").evaluate_all(
                            "(bars) => bars.map(b => b.style.width)"),["20%","100%","22.5%"])
                        if captures:captures.capture(page,"01-recovered","#e17-recovery",run_id=original,verdict="RECOVERED")
                        # A failed catalogue refresh must invalidate an old verified graph.
                        page.unroute("**/api/v1/incident-catalog")
                        page.route("**/api/v1/incident-catalog",lambda route:route.fulfill(status=503,body="unavailable"))
                        page.locator("#e17-catalog-read").click()
                        expect(page.locator("#e17-catalog-state")).to_contain_text("unavailable or invalid")
                        expect(page.locator("#e17-chart")).to_be_hidden()
                        expect(page.locator("#e17-proof")).to_have_text("")
                        expect(page.locator("#e17-comparison")).to_have_value("")
                        expect(page.locator("#e17-catalog-choice")).to_be_disabled()
                        page.locator("#e17-comparison").fill("RUN-"+"C"*16)
                        expect(page.locator("#e17-catalog-choice")).to_be_disabled()
                        expect(page.locator("#e17-chart")).to_be_hidden()
                        expect(page.locator("#e17-bars")).to_have_text("")
                        page.locator("#e17-read").click()
                        expect(page.locator("#e17-state")).to_have_text("UNKNOWN / DENY — recovery not verified")
                        expect(page.locator("#e17-chart")).to_be_hidden()
                        if captures:
                            captures.capture(page,"02-mismatch-denied","#e17-recovery",run_id=original,verdict="UNKNOWN")
                            captures.complete()
                    finally:
                        browser.close()
            finally:
                http.shutdown()
                worker.join(5)

    def test_typed_inventory_graph_and_invalid_edges(self):
        from playwright.sync_api import sync_playwright, expect
        root,child,app="NODE-CI-ROOT","NODE-CI-CHILD","NODE-CI-ENT-APP"
        payload={"classification":"SYNTHETIC_ENTERPRISE_INVENTORY",
                 "production_authorized":False,"operational_decision":"DENY",
                 "nodes":[{"node_id":root,"type":"service","name":"Root"},
                          {"node_id":child,"type":"service","name":"Child"},
                          {"node_id":app,"type":"application","name":"Application"}],
                 "edges":[{"source_id":child,"target_id":root,"relation_type":"depends"},
                          {"source_id":app,"target_id":child,"relation_type":"depends_on"}],
                 "incident_roots":[root,child]}
        with server() as http:
            worker=threading.Thread(target=http.serve_forever,daemon=True)
            worker.start()
            try:
                with sync_playwright() as pw:
                    browser=pw.chromium.launch(headless=True)
                    try:
                        page=browser.new_page(viewport={"width":390,"height":800})
                        page.route("**/api/v1/enterprise-inventory",lambda route:route.fulfill(json=payload))
                        page.goto("http://127.0.0.1:%d/" % http.server_port)
                        page.locator("header details > summary").click()
                        page.locator("#inventory-load").click()
                        expect(page.locator("#inventory-graph-state")).to_contain_text("1 direct typed relationships")
                        expect(page.locator("#inventory-graph")).to_contain_text("Child (service)")
                        expect(page.locator("#inventory-graph")).not_to_contain_text("Application")
                        page.locator("#inventory-root").select_option(child)
                        expect(page.locator("#inventory-graph-state")).to_contain_text("2 direct typed relationships")
                        expect(page.locator("#inventory-graph")).to_contain_text("depends_on")
                        payload["edges"].append({"source_id":app,"target_id":"NODE-CI-FOREIGN","relation_type":"depends_on"})
                        page.locator("#inventory-load").click()
                        expect(page.locator("#inventory-graph-state")).to_contain_text("invalid or unavailable inventory")
                        expect(page.locator("#inventory-graph")).to_have_text("")
                        expect(page.locator("#inventory-impact")).to_be_disabled()
                    finally:
                        browser.close()
            finally:
                http.shutdown()
                worker.join(5)

    def test_operator_timeline_desktop_navigation_and_scope(self):
        """Actual GAMMA HTML with a synthetic read-only enterprise context."""
        from pathlib import Path
        from urllib.parse import urlsplit, parse_qs
        from playwright.sync_api import sync_playwright, expect
        html=Path(__file__).with_name("operator.html").read_text()
        a,b="RUN-"+"A"*16,"RUN-"+"B"*16
        ia,ib="INC-FIXTURE-A","INC-FIXTURE-B"
        enterprise={"classification":"SYNTHETIC_ENTERPRISE_CONTEXT_E1",
                    "run_id":a,"incident_id":ia,"production_authorized":False,
                    "operational_decision":"DENY","observed_outage_established":False,
                    "causality_established":False,"potential_exposure":{},
                    "reported_user_ids":[],"root":"NODE-CI-ROOT","document_references":[],
                    "timeline":[{"source":"log:fixture","event_id":"EV1","resource":"NODE-CI-ROOT",
                                 "evidence_id":"E-FIXTURE-A","payload_hash":"a"*64,
                                 "occurred_at":"2026-01-01T10:00:00Z","message":"fixture incident A"}]}
        with sync_playwright() as pw:
            browser=pw.chromium.launch(headless=True)
            try:
                for width,height in ((1920,1080),(1440,900)):
                    with self.subTest(width=width,height=height):
                        page=browser.new_page(viewport={"width":width,"height":height})
                        requests=[]
                        def route_request(route):
                            url=urlsplit(route.request.url)
                            if url.path=="/" and url.netloc=="127.0.0.1:18080":
                                route.fulfill(content_type="text/html; charset=utf-8",body=html)
                            elif url.path=="/api/v1/enterprise-context":
                                requests.append((route.request.method,parse_qs(url.query)))
                                # The second request deliberately receives A, never B.
                                route.fulfill(json=enterprise)
                            else:
                                route.abort()
                        try:
                            page.route("**/*",route_request)
                            page.goto("http://127.0.0.1:18080/")
                            def select(rid,iid):
                                page.evaluate("""([rid,iid])=>{
                                    selectDynamicRun(rid,iid);
                                    document.querySelector('#overview-identity').textContent=rid+' · '+iid;
                                    document.querySelector('#overview-content').hidden=false;
                                }""",[rid,iid])
                            select(a,ia)
                            expect(page.locator("#enterprise-workbench")).to_be_hidden()
                            page.locator("#overview-timeline-open").click()
                            expect(page.locator("#enterprise-workbench")).to_be_visible()
                            expect(page.locator("#enterprise-workbench")).to_be_focused()
                            expect(page.locator("#enterprise-result")).to_contain_text(a)
                            expect(page.locator("#timeline-state")).to_have_text("1 scoped signals · "+a+" · DENY")
                            expect(page.locator("#timeline-signals")).to_contain_text("E-FIXTURE-A")
                            self.assertEqual(requests,[("GET",{"run_id":[a]})])
                            select(b,ib)
                            expect(page.locator("#enterprise-result")).to_have_text("UNKNOWN / DENY — selection changed")
                            expect(page.locator("#timeline-signals")).to_be_empty()
                            page.locator("header details > summary").click()
                            expect(page.locator("#enterprise-workbench")).to_be_hidden()
                            page.locator("#overview-timeline-open").click()
                            expect(page.locator("#enterprise-result")).to_have_text("UNKNOWN / DENY — enterprise context unavailable")
                            expect(page.locator("#timeline-signals")).to_be_empty()
                            self.assertEqual(requests,[("GET",{"run_id":[a]}),("GET",{"run_id":[b]})])
                        finally:
                            page.close()
            finally:
                browser.close()


    def test_enterprise_late_response_selection_fence(self):
        """A delayed response must not overwrite a newer Run."""
        from pathlib import Path
        from urllib.parse import urlsplit, parse_qs
        from playwright.sync_api import sync_playwright, expect

        html = Path(__file__).with_name("operator.html").read_text()
        a, b = "RUN-" + "A"*16, "RUN-" + "B"*16
        ia, ib = "INC-FIXTURE-A", "INC-FIXTURE-B"

        def receipt(run, incident, suffix):
            return {
                "classification": "SYNTHETIC_ENTERPRISE_CONTEXT_E1",
                "run_id": run,
                "incident_id": incident,
                "production_authorized": False,
                "operational_decision": "DENY",
                "observed_outage_established": False,
                "causality_established": False,
                "potential_exposure": {},
                "reported_user_ids": [],
                "root": "NODE-CI-ROOT",
                "document_references": [],
                "timeline": [{
                    "source": "log:fixture",
                    "event_id": "EV-" + suffix,
                    "resource": "NODE-CI-ROOT",
                    "evidence_id": "E-FIXTURE-" + suffix,
                    "payload_hash": suffix.lower()*64,
                    "occurred_at": "2026-01-01T10:00:00Z",
                    "message": "fixture incident " + suffix
                }]
            }

        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            page = browser.new_page(
                viewport={"width": 1920, "height": 1080}
            )
            pending = []
            requests = []

            def route_request(route):
                url = urlsplit(route.request.url)
                if url.path == "/" and url.netloc == "127.0.0.1:18080":
                    route.fulfill(content_type="text/html", body=html)
                elif url.path == "/api/v1/enterprise-context":
                    run = parse_qs(url.query)["run_id"][0]
                    requests.append(run)
                    if run == a:
                        pending.append(route)
                    elif run == b:
                        route.fulfill(json=receipt(b, ib, "B"))
                    else:
                        route.abort()
                else:
                    route.abort()

            try:
                page.route("**/*", route_request)
                page.goto("http://127.0.0.1:18080/")

                page.evaluate("""([r,i])=>{
                    selectDynamicRun(r,i);
                    window.pendingA=loadEnterpriseContext();
                }""", [a, ia])

                page.wait_for_function(
                    "()=>typeof window.pendingA !== 'undefined'"
                )

                # Pump Playwright events until request A is intercepted.
                import time
                deadline = time.monotonic() + 10
                while not pending and time.monotonic() < deadline:
                    page.wait_for_timeout(20)
                self.assertEqual(len(pending), 1)

                page.evaluate("""([r,i])=>{
                    selectDynamicRun(r,i);
                    window.pendingB=loadEnterpriseContext();
                }""", [b, ib])

                page.evaluate("()=>window.pendingB")

                expect(page.locator("#enterprise-result")).to_contain_text(b)
                expect(page.locator("#timeline-signals")).to_contain_text(
                    "E-FIXTURE-B"
                )

                before = page.locator("#enterprise-result").inner_text()

                pending[0].fulfill(json=receipt(a, ia, "A"))
                page.evaluate("()=>window.pendingA")

                self.assertEqual(requests, [a, b])
                self.assertEqual(
                    page.locator("#enterprise-result").inner_text(),
                    before
                )

                expect(page.locator("#timeline-signals")).to_contain_text(
                    "E-FIXTURE-B"
                )
                expect(page.locator("#timeline-signals")).not_to_contain_text(
                    "E-FIXTURE-A"
                )

                self.assertEqual(
                    page.evaluate("()=>selectedDynamicRun"), b
                )
            finally:
                browser.close()

    def test_e17_verify_open_desktop_navigation(self):
        """Real GAMMA HTML, synthetic selected Run; navigation must not call Verify."""
        from pathlib import Path
        from playwright.sync_api import sync_playwright, expect
        html=Path(__file__).with_name("operator.html").read_text()
        with sync_playwright() as pw:
            browser=pw.chromium.launch(headless=True)
            try:
                for width,height in ((1920,1080),(1600,1000),(1440,900)):
                    with self.subTest(width=width,height=height):
                        page=browser.new_page(viewport={"width":width,"height":height})
                        requests=[]
                        try:
                            page.route("**/*",lambda route:(requests.append(route.request.url),route.abort()))
                            page.set_content(html)
                            for rid in ("RUN-"+"A"*16,"RUN-"+"B"*16):
                                # Use the product selection handler without starting backend reads.
                                page.evaluate("""rid=>{
                                    selectDynamicRun(rid);
                                    document.querySelector('#overview-identity').textContent=rid+' · INC-FIXTURE';
                                    document.querySelector('#overview-content').hidden=false;
                                }""",rid)
                                expect(page.locator("#overview-verify-open")).to_be_visible()
                                expect(page.locator("#e17-recovery")).to_be_hidden()
                                requests.clear()
                                page.locator("#overview-verify-open").click()
                                expect(page.locator("#e17-original")).to_have_value(rid)
                                expect(page.locator("#e17-comparison")).to_have_value("")
                                expect(page.locator("#e17-catalog-read")).to_be_visible()
                                expect(page.locator("#e17-recovery")).to_be_focused()
                                expect(page.locator("#e17-state")).to_contain_text("UNKNOWN / DENY")
                                self.assertEqual(requests,[])
                                page.locator("header details > summary").click()
                                expect(page.locator("#e17-recovery")).to_be_hidden()
                                if rid == "RUN-"+"A"*16:
                                    # Simulate a previous result behind the closed menu, then
                                    # change the overview selection without opening Verify again.
                                    page.evaluate("""nextRun=>{
                                        rememberOverviewRun(nextRun,"Second run");
                                        document.querySelector("#e17-comparison").value="RUN-"+"C".repeat(16);
                                        const state=document.querySelector("#e17-state");
                                        state.textContent="RECOVERED";
                                        state.dataset.verdict="RECOVERED";
                                        document.querySelector("#e17-proof").textContent="old receipt";
                                        const candidates=document.querySelector("#e17-catalog-choice");
                                        candidates.append(new Option("Old candidate","RUN-"+"C".repeat(16)));
                                        candidates.disabled=false;
                                        const select=document.querySelector("#overview-run");
                                        select.value=nextRun;
                                        select.dispatchEvent(new Event("change",{bubbles:true}));
                                    }""","RUN-"+"B"*16)
                                    expect(page.locator("#overview-run")).to_have_value("RUN-"+"B"*16)
                                    expect(page.locator("#e17-original")).to_have_value("")
                                    expect(page.locator("#e17-comparison")).to_have_value("")
                                    expect(page.locator("#e17-state")).to_contain_text("UNKNOWN / DENY")
                                    self.assertIsNone(page.locator("#e17-state").get_attribute("data-verdict"))
                                    expect(page.locator("#e17-proof")).to_be_empty()
                                    expect(page.locator("#e17-catalog-choice")).to_be_disabled()
                                    expect(page.locator("#e17-catalog-choice option")).to_have_count(1)
                                    self.assertEqual(requests,[])
                        finally:
                            page.close()
            finally:
                browser.close()

    def test_e17_operator_explicit_controls_and_selection_fence(self):
        self._e17_operator_controls(390,800)

    def test_desktop_e17_operator_controls(self):
        for width,height in ((1366,768),(1440,900),(1600,1000),(1920,1080)):
            with self.subTest(width=width,height=height):
                self._e17_operator_controls(width,height)

    def _e17_operator_controls(self,width,height):
        from playwright.sync_api import sync_playwright, expect
        from copilot_context import answer
        import os
        from gamma_browser_evidence import BrowserEvidence
        from pathlib import Path
        directory=os.environ.get('GAMMA_FIXTURE_CAPTURES') if width==390 else os.environ.get('GAMMA_DESKTOP_COMMAND_CAPTURES')
        if directory and width!=390:directory=Path(directory)/f'commands-{width}x{height}'
        captures=BrowserEvidence(directory,os.environ['GAMMA_CAPTURE_SHA'],'FIXTURE_BROWSER_COMMANDS_NOT_REAL_WORKER') if directory else None
        def shot(page,name,selector='#e17-operator-panel',run_id=None):
            if captures is not None:captures.capture(page,name,selector,run_id=run_id)
        a,b="RUN-"+"A"*16,"RUN-"+"B"*16
        ia,ib="INC-CI-INGEST-"+"a"*32,"INC-CI-INGEST-"+"b"*32
        fence={"production_authorized":False,"operational_decision":"DENY"}
        catalog={**fence,"classification":"SYNTHETIC_GAMMA_INCIDENT_CATALOG",
                 "tenant_acl_qualified":False,"bounded":True,"limit":50,"truncated":False,
                 "items":[{"run_id":rid,"incident_id":iid,"mode":"DEMO","status":"CREATED",
                           "severity":"P2","created_at":"2026-01-01T10:00:00Z"}
                          for rid,iid in ((a,ia),(b,ib))]}
        def context(rid,iid):
            core={"classification":"SYNTHETIC_CANONICAL_RUN","production_authorized":False,
                  "tenant_acl_qualified":False,"policy":"DENY","rca":"UNKNOWN",
                  "run":{"run_id":rid,"incident_id":iid,"mode":"DEMO","status":"CREATED"}}
            details={"classification":"SYNTHETIC_LAB_CONTEXT","run_id":rid,"production_authorized":False,
                     "tenant_acl_qualified":False,"policy":"DENY","rca":"UNKNOWN",
                     "affected":[{"node_id":"NODE-CI-ROOT","depth":0}],
                     "evidence":[{"evidence_id":"E1","payload_hash":"a"*64},
                                 {"evidence_id":"E2","payload_hash":"b"*64}]}
            return {"core":core,"context":details,"copilot":answer(core,details),
                    "binding":"VERIFIED_DYNAMIC_LAB_NODE","production_authorized":False}
        posts=[]
        fail=[False]
        receipt={"receipt_id":"HITL-"+"a"*32,"receipt_sha256":"b"*64}
        with server() as http:
            worker=threading.Thread(target=http.serve_forever,daemon=True)
            worker.start()
            try:
                with sync_playwright() as pw:
                    browser=pw.chromium.launch(headless=True)
                    try:
                        page=browser.new_page(viewport={"width":width,"height":height})
                        page.route("**/api/v1/incident-catalog",lambda r:r.fulfill(json=catalog))
                        page.route("**/api/v1/incident-context/dynamic?*",lambda r:r.fulfill(json=context(a,ia) if a in r.request.url else context(b,ib)))
                        def commands(route):
                            url=route.request.url
                            if route.request.method=="GET":
                                if a in url:
                                    route.fulfill(json={**fence,"run_id":a,"incident_id":ia,"state":"AVAILABLE"})
                                else:
                                    route.fulfill(status=404,body="unavailable")
                                return
                            action=url.rsplit("/",1)[1]
                            posts.append((action,route.request.post_data_json))
                            if action=="request":
                                route.fulfill(json={**fence,"run_id":a,"decision":"HUMAN_APPROVAL","request_id":"k"*32})
                            elif action=="decide":
                                route.fulfill(json={**fence,"run_id":a,"decision":"SIMULATE_ONLY",**receipt})
                            elif fail[0]:
                                route.fulfill(status=503,body="unavailable")
                            else:
                                route.fulfill(json={**fence,"run_id":a,"state":"SUBMITTED","disposition":"ATTEMPTED","verification":"UNKNOWN","automatic_retry":False})
                        page.route("**/api/v1/e17/operator/**",commands)
                        page.goto("http://127.0.0.1:%d/" % http.server_port)
                        page.locator("#overview-persisted-refresh").click()
                        expect(page.locator("#overview-persisted-status")).to_contain_text("2 persisted DEMO runs")
                        shot(page,"01-catalogue","#operator-overview")
                        def select(rid):
                            journey=page.locator("#ux-case nav button")
                            if journey.count() and page.locator("#ux-case").is_visible():
                                journey.first.click()
                            page.locator("#overview-persisted").select_option(rid)
                            page.locator("#overview-persisted-open").click()
                            if journey.count():
                                expect(page.locator("#ux-run")).to_have_text(rid)
                                journey.nth(2).click()
                        def approve(prefix=None):
                            expect(page.locator("#e17-op-request")).to_be_enabled()
                            page.locator("#e17-op-request").click()
                            expect(page.locator("#e17-op-approve")).to_be_enabled()
                            if prefix:shot(page,prefix+"-request",run_id=a)
                            page.locator("#e17-op-approve").click()
                            expect(page.locator("#e17-op-submit")).to_be_enabled()
                            if prefix:shot(page,prefix+"-approved",run_id=a)
                        select(a)
                        expect(page.locator("#e17-op-request")).to_be_enabled()
                        self.assertEqual(posts,[])
                        shot(page,"02-context","#overview-content",a)
                        approve("03")
                        self.assertEqual([x[0] for x in posts],["request","decide"])
                        select(b)
                        expect(page.locator("#e17-op-state")).to_contain_text("no verified active LAB target")
                        expect(page.locator("#e17-op-submit")).to_be_disabled()
                        expect(page.locator("#e17-op-receipt")).to_have_text("")
                        shot(page,"04-selection-invalidated",run_id=b)
                        select(a)
                        approve()
                        page.locator("#e17-op-submit").click()
                        expect(page.locator("#e17-op-state")).to_contain_text("SUBMITTED / DENY — Verify UNKNOWN")
                        expect(page.locator("#e17-op-submit")).to_be_disabled()
                        self.assertEqual(posts[-1],("submit",{"run_id":a,**receipt}))
                        self.assertEqual(sum(action=="submit" for action,_ in posts),1)
                        shot(page,"05-submitted-verify-unknown",run_id=a)
                        # Simulate another independent fixture attempt with ambiguous transport.
                        select(b);select(a)
                        approve()
                        fail[0]=True
                        page.locator("#e17-op-submit").click()
                        expect(page.locator("#e17-op-state")).to_contain_text("command unconfirmed; no automatic retry")
                        expect(page.locator("#e17-op-submit")).to_be_disabled()
                        self.assertEqual(sum(action=="submit" for action,_ in posts),2)
                        shot(page,"06-ambiguous-no-retry",run_id=a)
                        if captures is not None:captures.complete()
                    finally:
                        browser.close()
            finally:
                http.shutdown()
                worker.join(5)

    def test_persisted_catalog_invalidates_stale_context_and_checks_incident(self):
        self._persisted_catalog_selection_fence(390, 800)

    def test_operations_studio_desktop_catalog_and_selection_fence(self):
        for width, height in ((1366, 768), (1440, 900), (1600, 1000), (1920, 1080)):
            with self.subTest(width=width, height=height):
                self._persisted_catalog_selection_fence(width, height)

    def _persisted_catalog_selection_fence(self, width, height):
        from playwright.sync_api import sync_playwright, expect
        from copilot_context import answer
        a,b="RUN-"+"A"*16,"RUN-"+"B"*16
        ia,ib="INC-CI-INGEST-"+"a"*32,"INC-CI-INGEST-"+"b"*32
        fence={"production_authorized":False,"operational_decision":"DENY"}
        catalog={**fence,"classification":"SYNTHETIC_GAMMA_INCIDENT_CATALOG",
                 "tenant_acl_qualified":False,"bounded":True,"limit":50,"truncated":False,
                 "items":[{"run_id":rid,"incident_id":iid,"mode":"DEMO","status":"CREATED",
                           "severity":"P2","created_at":"2026-01-01T10:00:00Z"}
                          for rid,iid in ((a,ia),(b,ib))]}
        def context(rid,iid):
            core={"classification":"SYNTHETIC_CANONICAL_RUN","production_authorized":False,
                  "tenant_acl_qualified":False,"policy":"DENY","rca":"UNKNOWN",
                  "run":{"run_id":rid,"incident_id":iid,"mode":"DEMO","status":"CREATED"}}
            details={"classification":"SYNTHETIC_LAB_CONTEXT","run_id":rid,"production_authorized":False,
                     "tenant_acl_qualified":False,"policy":"DENY","rca":"UNKNOWN",
                     "affected":[{"node_id":"NODE-CI-ROOT","depth":0}],
                     "evidence":[{"evidence_id":"E1","payload_hash":"a"*64},
                                 {"evidence_id":"E2","payload_hash":"b"*64}]}
            return {"core":core,"context":details,"copilot":answer(core,details),
                    "binding":"VERIFIED_DYNAMIC_LAB_NODE","production_authorized":False}
        payload_a,payload_b=context(a,ia),context(b,ib)
        mismatch=context(b,ia)
        unavailable=[False]
        bad_identity=[False]
        with server() as http:
            worker=threading.Thread(target=http.serve_forever,daemon=True)
            worker.start()
            try:
                with sync_playwright() as pw:
                    browser=pw.chromium.launch(headless=True)
                    try:
                        page=browser.new_page(viewport={"width":width,"height":height})
                        def catalog_route(route):
                            if unavailable[0]:
                                route.fulfill(status=503,body="unavailable")
                            else:
                                route.fulfill(json=catalog)
                        page.route("**/api/v1/incident-catalog",catalog_route)
                        page.route("**/api/v1/incident-context/dynamic?*",
                                   lambda route:route.fulfill(json=mismatch if bad_identity[0] else payload_b))
                        page.goto("http://127.0.0.1:%d/" % http.server_port)
                        expect(page.locator("#overview-content")).to_be_hidden()
                        expect(page.locator("#e17-op-submit")).to_be_disabled()
                        page.locator("#overview-persisted-refresh").click()
                        expect(page.locator("#overview-persisted-status")).to_contain_text("2 persisted DEMO runs")
                        page.evaluate("""rid => {
                            const fetchOriginal=window.fetch.bind(window);
                            window.fetch=(url,options)=>{
                                if(typeof url==="string"&&url.includes("/incident-context/dynamic?run_id="+rid))
                                    return new Promise(resolve=>{window.__releaseCatalogueContext=resolve;});
                                return fetchOriginal(url,options);
                            };
                        }""",a)
                        page.locator("#overview-persisted").select_option(a)
                        page.locator("#overview-persisted-open").click()
                        expect(page.locator("#dynamic-hitl-request")).to_be_disabled()
                        self.assertTrue(page.evaluate("typeof window.__releaseCatalogueContext === 'function'"))
                        page.locator("#overview-persisted").select_option(b)
                        expect(page.locator("#overview-content")).to_be_hidden()
                        expect(page.locator("#dynamic-hitl-request")).to_be_disabled()
                        page.locator("#overview-persisted-open").click()
                        expect(page.locator("#overview-identity")).to_contain_text(ib)
                        expect(page.locator("#dynamic-hitl-request")).to_be_enabled()
                        if width >= 1360:
                            expect(page.locator("#overview-content")).to_be_visible()
                            page.locator(".gamma-journey button[data-ux=\"0\"]").click()
                            expect(page.locator(".gamma-catalogue")).to_be_visible()
                            queue = page.locator("#queue-view")
                            expect(queue.locator("tbody tr")).to_have_count(2)
                            filters = page.locator(".gamma-queue-filter-panel")
                            self.assertFalse(filters.evaluate("(el) => el.open"))
                            queue.scroll_into_view_if_needed()
                            row = queue.locator("tbody tr").first.bounding_box()
                            self.assertIsNotNone(row)
                            self.assertGreaterEqual(row["y"], 0)
                            self.assertLessEqual(row["y"] + row["height"], height)
                            self.assertTrue(page.evaluate("""() => {
                                const queue=document.querySelector(".gamma-queue");
                                const secondary=document.querySelector(".gamma-secondary");
                                return Boolean(queue.compareDocumentPosition(secondary) & Node.DOCUMENT_POSITION_FOLLOWING) &&
                                    queue.getBoundingClientRect().top < secondary.getBoundingClientRect().top;
                            }"""))
                            filters.locator("summary").click()
                            page.locator("#queue-query").fill(a)
                            expect(queue.locator("tbody tr")).to_have_count(1)
                            expect(queue.locator("tbody tr")).to_contain_text(a)
                            expect(page.locator("#overview-identity")).to_contain_text(ib)
                            page.locator("#queue-query").fill("")
                            expect(queue.locator("tbody tr")).to_have_count(2)
                            filters.locator("summary").click()
                            # The current desktop journey displays one stage at a time.
                            # Check actual visible geometry, not the retired simultaneous panes.
                            expect(page.locator(".gamma-studio-context")).to_be_hidden()
                            def assert_stage_geometry(selector):
                                target = page.locator(selector)
                                expect(target).to_be_visible()
                                box = target.bounding_box()
                                self.assertIsNotNone(box)
                                self.assertGreater(box["width"], 300)
                                self.assertGreaterEqual(box["x"], 0)
                                self.assertLessEqual(box["x"] + box["width"], width + 1)
                                self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"))
                            assert_stage_geometry(".gamma-catalogue")
                            page.locator('.gamma-journey button[data-ux="1"]').click()
                            expect(page.locator(".gamma-catalogue")).to_be_hidden()
                            assert_stage_geometry(".gamma-studio-context")
                            page.locator('.gamma-journey button[data-ux="2"]').click()
                            expect(page.locator(".gamma-studio-context")).to_be_hidden()
                            assert_stage_geometry("#overview-policy")
                            page.locator('.gamma-journey button[data-ux="0"]').click()
                            # Optional evidence capture; synthetic API fixtures, not runtime proof.
                            import os
                            from pathlib import Path
                            output = os.environ.get("GAMMA_DESKTOP_SCREENSHOTS")
                            if output:
                                folder = Path(output)
                                folder.mkdir(parents=True, exist_ok=True)
                                page.locator("#operator-overview").scroll_into_view_if_needed()
                                page.screenshot(path=str(folder / f"gamma-{width}x{height}-catalog-context.png"))
                        page.evaluate("""async payload=>{
                            window.__releaseCatalogueContext({ok:true,json:async()=>payload});
                            await Promise.resolve();
                            await Promise.resolve();
                        }""",payload_a)
                        expect(page.locator("#overview-identity")).to_contain_text(ib)
                        expect(page.locator("#context-result")).not_to_contain_text(ia)
                        # One action, two existing read-only endpoints, no action/AI POST.
                        from urllib.parse import urlparse, parse_qs
                        calls=[]
                        def journey_route(route):
                            request=route.request
                            url=urlparse(request.url)
                            rid=parse_qs(url.query).get("run_id",[""])[0]
                            calls.append((request.method,url.path,rid))
                            if url.path.endswith("autonomous-progress"):
                                route.fulfill(json={**fence,"classification":"SYNTHETIC_AUTONOMOUS_PROGRESS",
                                    "run_id":rid,"state":"NO_LOCAL_DISPATCH","journal":None,"learn":None,
                                    "action_authorized":False})
                            else:
                                route.fulfill(json={**fence,"classification":"SYNTHETIC_MEASURED_RESOLUTION_CATALOG",
                                    "run_id":rid,"state":"NO_LOCAL_REFERENCE","cases":[],"observed_evidence":False})
                        page.route("**/api/v1/autonomous-progress?*",journey_route)
                        page.route("**/api/v1/resolution-memory?*",journey_route)
                        posts=[]
                        def observe(request):
                            if request.method!="GET":posts.append(request.method)
                        page.on("request",observe)
                        page.locator('.gamma-journey button[data-ux="3"]').click()
                        page.locator("#overview-journey-read").click()
                        expect(page.locator("#overview-autonomy-state")).to_contain_text("No local autonomous dispatch")
                        expect(page.locator("#overview-memory-state")).to_contain_text("No local measured resolution reference")
                        self.assertCountEqual(calls,[("GET","/api/v1/autonomous-progress",b),
                            ("GET","/api/v1/resolution-memory",b)])
                        self.assertEqual(posts,[])
                        page.remove_listener("request",observe)
                        page.locator('.gamma-journey button[data-ux="0"]').click()
                        page.locator("#overview-persisted").select_option(a)
                        expect(page.locator("#overview-content")).to_be_hidden()
                        expect(page.locator("#overview-autonomy-cards")).to_be_hidden()
                        expect(page.locator("#overview-memory-cases")).to_be_hidden()
                        expect(page.locator("#overview-memory-state")).to_have_text("No memory read for this selection.")
                        unavailable[0]=True
                        page.locator("#overview-persisted-refresh").click()
                        expect(page.locator("#overview-persisted-status")).to_contain_text("unavailable or unverified")
                        expect(page.locator("#overview-content")).to_be_hidden()
                        expect(page.locator("#overview-identity")).to_have_text("")
                        expect(page.locator("#dynamic-hitl-request")).to_be_disabled()
                        unavailable[0]=False
                        bad_identity[0]=True
                        page.locator("#overview-persisted-refresh").click()
                        expect(page.locator("#overview-persisted-status")).to_contain_text("2 persisted DEMO runs")
                        page.locator("#overview-persisted").select_option(b)
                        page.locator("#overview-persisted-open").click()
                        expect(page.locator("#context-result")).to_contain_text("unavailable or unverified")
                        expect(page.locator("#overview-content")).to_be_hidden()
                        expect(page.locator("#dynamic-hitl-request")).to_be_disabled()
                    finally:
                        browser.close()
            finally:
                http.shutdown()
                worker.join(5)
