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
        from playwright.sync_api import sync_playwright,expect
        ctx=context(campaign("NETWORK_PACKET_LOSS",recover=True))
        a=RID
        ia=ctx[0]["run"]["incident_id"]
        b="RUN-"+"B"*16
        ib="INC-CI-INGEST-"+"b"*32
        def reader(rid):
            if rid!=a:raise ValueError("foreign fixture run")
            return deepcopy(ctx)
        def browser_context(rid,iid):
            c={"classification":"SYNTHETIC_CANONICAL_RUN","production_authorized":False,
               "tenant_acl_qualified":False,"policy":"DENY","rca":"UNKNOWN",
               "run":{"run_id":rid,"incident_id":iid,"mode":"DEMO","status":"CREATED"}}
            d={"classification":"SYNTHETIC_LAB_CONTEXT","run_id":rid,"production_authorized":False,
               "tenant_acl_qualified":False,"policy":"DENY","rca":"UNKNOWN",
               "affected":[{"node_id":ctx[1]["root"],"depth":0}],"evidence":ctx[1]["evidence"]}
            return {"core":c,"context":d,"copilot":answer(c,d),"binding":"VERIFIED_DYNAMIC_LAB_NODE","production_authorized":False}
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
                            for width,height in ((1440,900),(1600,1000),(1920,1080)):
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
                                    page.locator("#overview-persisted").select_option(rid)
                                    page.locator("#overview-persisted-open").click()
                                    expect(button).to_be_enabled()
                                select(a)
                                self.assertEqual(requests,[])
                                button.click()
                                expect(state).to_contain_text("Persisted Enterprise advisory / DENY")
                                expect(result).to_contain_text("NETWORK_PACKET_LOSS")
                                expect(result).to_contain_text("OBSERVATION_SUPPORTED")
                                expect(result).to_contain_text("Root cause UNKNOWN")
                                expect(result).to_contain_text(saved["review_id"])
                                expect(result).to_contain_text("15 tokens")
                                self.assertEqual(requests[-1][1],{"run_id":a})
                                target=os.environ.get("GAMMA_PROXY_SCREENSHOTS")
                                if target:
                                    Path(target).mkdir(parents=True,exist_ok=True)
                                    page.locator("#overview-enterprise-proxy-panel").screenshot(path=str(Path(target)/f"enterprise-proxy-{width}x{height}.png"))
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
                                    page.locator("#overview-persisted").select_option(b)
                                    route.fulfill(json=snapshot)
                                page.route(endpoint,late)
                                button.click()
                                expect(button).to_be_disabled()
                                expect(result).to_be_empty()
                                self.assertTrue(all(url.endswith("/ai-readback") for url,_ in requests))
                                page.close()
                        finally:browser.close()
                        calls.assert_not_called()
                finally:http.shutdown();t.join(2)


if __name__=="__main__":
    unittest.main()
