"""Native HTML Chromium regression with explicitly synthetic HTTP fixtures."""
import copy
import threading
import unittest
from http_demo import server

class ComparisonDesktop(unittest.TestCase):
    def test_comparison_and_refresh(self):
        from playwright.sync_api import sync_playwright, expect
        runs=["RUN-"+c*16 for c in "AB"]
        incidents=["INC-CI-INGEST-"+c*32 for c in "ab"]
        catalogue={"production_authorized":False,"operational_decision":"DENY",
                   "classification":"SYNTHETIC_GAMMA_INCIDENT_CATALOG","tenant_acl_qualified":False,
                   "bounded":True,"limit":50,"truncated":False,"items":[
                       {"run_id":r,"incident_id":i,"mode":"DEMO","status":"CREATED",
                        "severity":"P2","created_at":"2026-01-01T10:00:00Z"} for r,i in zip(runs,incidents)]}
        def summary(selected):
            rows=[]
            for rid in selected:
                n=runs.index(rid)
                rows.append({"run_id":rid,"incident_id":incidents[n],
                    "incident_type":["VCENTER_API_DOWN","NAS_PROTOCOL_UNAVAILABLE"][n],
                    "verdict":["RECOVERED","NOT_RECOVERED"][n],
                    "phases":{k:{"successes":v,"total":5,"success_percent":20*v}
                              for k,v in zip(("baseline","incident","after"),(5,0,5 if n==0 else 0))},
                    "dossier_sha256":"a"*64,"operational_decision":"DENY"})
            recovered=sum(r["verdict"]=="RECOVERED" for r in rows)
            return {"classification":"SYNTHETIC_GAMMA_HISTORICAL_COMPARISON",
                    "historical_only":True,"live_runtime_bound":False,"production_authorized":False,
                    "operational_decision":"DENY","episode_count":len(rows),"recovered_count":recovered,
                    "not_recovered_count":len(rows)-recovered,"rows":rows}
        mutation=[None]
        with server() as http:
            thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
            try:
                with sync_playwright() as pw:
                    browser=pw.chromium.launch(headless=True)
                    try:
                        page=browser.new_page(viewport={"width":1920,"height":1080})
                        errors=[]
                        page.on("pageerror",lambda e:errors.append(str(e)))
                        page.route("**/api/v1/incident-catalog",lambda r:r.fulfill(json=catalogue))
                        def respond(route):
                            selected=route.request.post_data_json["run_ids"]
                            self.assertEqual(set(selected),set(runs))
                            data=summary(selected)
                            if mutation[0]:mutation[0](data)
                            route.fulfill(json=data)
                        page.route("**/api/v1/enterprise-proxy/comparison",respond)
                        page.goto("http://127.0.0.1:%d/"%http.server_port)
                        refresh=page.locator("#overview-persisted-refresh")
                        refresh.click()
                        expect(page.locator("#overview-persisted-status")).to_contain_text("2 persisted DEMO runs")
                        page.locator("#overview-comparison-refresh").click()
                        select=page.locator("#overview-comparison-runs")
                        select.select_option(runs)
                        button=page.locator("#overview-comparison-read")
                        panel=page.locator("#overview-comparison-result")
                        state=page.locator("#overview-comparison-state")
                        button.click()
                        expect(panel).to_be_visible()
                        expect(panel.locator("tbody tr")).to_have_count(2)
                        for rid,after in zip(runs,("5/5 (100%)","0/5 (0%)")):
                            expect(panel.locator("tbody tr").filter(has_text=rid).locator("td").nth(3)).to_have_text(after)
                        for change in (lambda d:d.update(production_authorized=True),
                                       lambda d:d["rows"][0].update(run_id="RUN-"+"C"*16),
                                       lambda d:d["rows"][0]["phases"]["after"].update(success_percent=99)):
                            mutation[0]=change
                            button.click()
                            expect(state).to_contain_text("UNKNOWN / DENY")
                            expect(panel).to_be_empty()
                            expect(panel).to_be_hidden()
                        mutation[0]=None
                        button.click()
                        expect(panel).to_be_visible()
                        refresh.click()
                        expect(panel).to_be_empty()
                        expect(panel).to_be_hidden()
                        expect(select.locator("option")).to_have_count(0)
                        expect(button).to_be_disabled()
                        self.assertFalse(errors,errors)
                    finally:browser.close()
            finally:http.shutdown();thread.join(5)

if __name__=="__main__":unittest.main()
