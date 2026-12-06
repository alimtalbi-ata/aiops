"""Native HTML Chromium regression with explicitly synthetic HTTP fixtures."""
import hashlib
import json
import os
from pathlib import Path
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
                    "diagnostic":{"state":"OBSERVATION_SUPPORTED","root_cause":"UNKNOWN",
                        "invocations":[{"role":"ANALYST","model":"fixture-analyst","status":"VALIDATED","latency_ms":2000,"total_tokens":250},
                                       {"role":"CRITIC","model":"fixture-critic","status":"VALIDATED","latency_ms":23000,"total_tokens":350}]},
                    "intervention":{"status":"COMPLETED","sha256":"b"*64},
                    "evidence_counts":{"original":4,"comparison":3},
                    "potential_impact":{"classification":"SYNTHETIC_LAB_POTENTIAL_IMPACT",
                        "root":"NODE-CI-FIXTURE-"+str(n),"node_count_including_root":6,
                        "depth_counts":[{"depth":0,"count":1},{"depth":1,"count":2},{"depth":2,"count":3}],
                        "impact_snapshot_sha256":"c"*64,"historical_topology_attested":False,
                        "measured_business_impact":False,"causality_established":False},
                    "business_context":{"classification":"SYNTHETIC_ENTERPRISE_POTENTIAL_EXPOSURE",
                        "root":"NODE-CI-FIXTURE-"+str(n),"topology_sha256":"d"*64,
                        "groups":{k:([{"node_id":"NODE-CI-FIXTURE-APP","name":"Fixture payment","type":"application","site":"Fixture Paris"}] if k=="applications" else [])
                                  for k in ("applications","groups","users","sites","technical","assets","infrastructure","application_hosts")},
                        "historical_topology_attested":False,"observed_outage_established":False,
                        "causality_established":False,"production_authorized":False,"operational_decision":"DENY"},
                    "learn_eligible":False,"worker_action_verified":False,"inference_performed":False,
                    "dossier_sha256":"a"*64,"operational_decision":"DENY"})
            for row in rows:
                row["persistence"]={"classification":"GUARDED_HISTORICAL_RECEIPTS",
                    "original_run_id":row["run_id"],
                    "comparison_run_id":"RUN-"+("C" if row["run_id"]==runs[0] else "D")*16,
                    "receipt_sha256":{"admission":"e"*64,"intervention":row["intervention"]["sha256"],
                        "verify":"f"*64,"comparison":"1"*64,"dossier":row["dossier_sha256"]},
                    "historical_only":True,"live_sql_attested":False,
                    "service_restart_attested":False,"production_authorized":False}
                for m in row["diagnostic"]["invocations"]:
                    m.update(prompt_tokens=m["total_tokens"]-50,completion_tokens=50,
                             request_count=1,retry_count=0,request_bytes=1000,
                             prompt_version="E33_V2",usage_source="fixture",ttft_ms=None,
                             provider_identity_attested=False)
            # One missing measurement is not a measured zero.
            if len(rows)>1:
                rows[1]["diagnostic"]["invocations"][0]["request_bytes"]=None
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
                        cards=panel.locator(".gamma-comparison-intelligence article")
                        expect(cards).to_have_count(2)
                        for card in cards.all():
                            for value in ("ANALYST · fixture-analyst","CRITIC · fixture-critic","2.000 s","23.000 s","250 tokens · VALIDATED","350 tokens · VALIDATED","Root cause: UNKNOWN","4 original + 3 comparison Evidence","Worker identity not attested","Learn not eligible"):
                                expect(card).to_contain_text(value)
                        ops=panel.locator(".gamma-ai-operations")
                        expect(ops).to_have_count(1)
                        expect(ops).to_contain_text("Validated receipts: 4 / 4 expected")
                        analyst=ops.locator(".overview-kpis > div").filter(has_text="ANALYST")
                        critic=ops.locator(".overview-kpis > div").filter(has_text="CRITIC")
                        for value in ("Median latency: 2.000 s","Total tokens: 500 (2/2 reported)","Prompt tokens: 400 (2/2 reported)","Completion tokens: 100 (2/2 reported)","Retries: 0 (2/2 reported)","Request bytes: 1000 (1/2 reported)"):
                            expect(analyst).to_contain_text(value)
                        for value in ("Median latency: 23.000 s","Total tokens: 700 (2/2 reported)","Prompt tokens: 600 (2/2 reported)","Request bytes: 2000 (2/2 reported)"):
                            expect(critic).to_contain_text(value)
                        detail=cards.first.locator(".gamma-model-telemetry").first
                        detail.locator("summary").click()
                        expect(detail.get_by_text("E33_V2",exact=True)).to_be_visible()
                        expect(detail.get_by_text("unavailable",exact=True)).to_be_visible()
                        detail.locator("summary").click()
                        persistence=panel.locator(".gamma-data-persistence")
                        expect(persistence).to_have_count(1)
                        expect(persistence).to_contain_text("Guarded dossiers: 2 / 2 selected")
                        for label,value in (("Original Runs","2"),("Comparison Runs","2"),("Receipt fingerprints","10")):
                            tile=persistence.locator(".overview-kpis > div").filter(has_text=label)
                            expect(tile.locator("p")).to_have_text(value)
                        details=cards.locator(".gamma-persistence-receipts")
                        expect(details).to_have_count(2)
                        for section,rid,comparison in zip(details.all(),runs,("RUN-"+"C"*16,"RUN-"+"D"*16)):
                            expect(section).to_contain_text("Original: "+rid)
                            expect(section).to_contain_text("Comparison: "+comparison)
                            section.locator("summary").click()
                            expect(section.locator("dd")).to_have_text(["e"*64,"b"*64,"f"*64,"1"*64,"a"*64])
                            section.locator("summary").click()
                        exposures=cards.locator(".gamma-business-exposure")
                        expect(exposures).to_have_count(2)
                        for exposure in exposures.all():
                            expect(exposure.locator(".overview-kpis > div")).to_have_count(8)
                            expect(exposure.locator(".overview-kpis > div").first).to_contain_text("Applications")
                            expect(exposure.locator(".overview-kpis > div").first.locator("p")).to_have_text("1")
                            expect(exposure).to_contain_text("no observed outage")
                            exposure.locator("summary").click()
                            expect(exposure.get_by_text("Fixture payment · application · Fixture Paris · NODE-CI-FIXTURE-APP",exact=True)).to_be_visible()
                            exposure.locator("summary").click()
                        impacts=cards.locator(".gamma-comparison-impact:not(.gamma-business-exposure)")
                        expect(impacts).to_have_count(2)
                        for impact in impacts.all():
                            expect(impact).to_contain_text("6 potential nodes including root")
                            expect(impact).to_contain_text("Depth 2 · 3")
                            expect(impact).to_contain_text("not historical topology or measured business outage")
                            expect(impact.locator("progress")).to_have_count(3)
                        focus=page.locator("#overview-comparison-focus")
                        workspace=page.locator("#overview-comparison-panel")
                        focus.click()
                        expect(focus).to_have_attribute("aria-pressed","true")
                        bounds=workspace.bounding_box()
                        self.assertIsNotNone(bounds)
                        for key,expected in (("width",1920),("height",1080),("x",0),("y",0)):
                            self.assertAlmostEqual(bounds[key],expected,delta=2)
                        expect(panel.locator("tbody tr")).to_have_count(2)
                        focus.press("Escape")
                        expect(focus).to_have_attribute("aria-pressed","false")
                        expect(panel.locator("tbody tr")).to_have_count(2)
                        focus.click()
                        expect(focus).to_have_attribute("aria-pressed","true")
                        capture_dir=os.environ.get("GAMMA_COMPARISON_CAPTURES")
                        if capture_dir:
                            out=Path(capture_dir)
                            out.mkdir(parents=True,exist_ok=True)
                            section=page.locator("#overview-comparison-panel")
                            section.evaluate("(el) => {el.scrollTop=0;}")
                            page.evaluate("document.body.insertAdjacentElement('afterbegin', Object.assign(document.createElement('div'), {textContent:'SYNTHETIC HTTP FIXTURE — NOT LIVE RUNTIME'}))")
                            section.evaluate("(el) => {const p=document.createElement('p');p.textContent='SYNTHETIC HTTP FIXTURE — NOT LIVE RUNTIME';p.style.fontWeight='bold';el.prepend(p);el.scrollTop=0;}")
                            capture=out/"gamma-comparison-fixture-1920x1080.png"
                            page.screenshot(path=str(capture),animations="disabled")
                            capture_sha=hashlib.sha256(capture.read_bytes()).hexdigest()
                            cards.first.evaluate("(el) => el.scrollIntoView({block:'start'})")
                            diagnostic_capture=out/"gamma-diagnostics-fixture-1920x1080.png"
                            page.screenshot(path=str(diagnostic_capture),animations="disabled")
                            diagnostic_sha=hashlib.sha256(diagnostic_capture.read_bytes()).hexdigest()
                        focus.click()
                        expect(focus).to_have_attribute("aria-pressed","false")
                        expect(panel.locator("tbody tr")).to_have_count(2)
                        for change in (lambda d:d.update(production_authorized=True),
                                       lambda d:d["rows"][0].update(run_id="RUN-"+"C"*16),
                                       lambda d:d["rows"][0]["phases"]["after"].update(success_percent=99),
                                       lambda d:d["rows"][0]["diagnostic"]["invocations"][1].update(role="ANALYST"),
                                       lambda d:d["rows"][0]["diagnostic"]["invocations"][0].update(latency_ms=-1),
                                       lambda d:d["rows"][0]["persistence"].update(original_run_id="RUN-"+"F"*16),
                                       lambda d:d["rows"][0]["persistence"].update(comparison_run_id=runs[1]),
                                       lambda d:d["rows"][1]["persistence"].update(comparison_run_id=d["rows"][0]["persistence"]["comparison_run_id"]),
                                       lambda d:d["rows"][0]["persistence"].update(live_sql_attested=True),
                                       lambda d:d["rows"][0]["persistence"].update(service_restart_attested=True),
                                       lambda d:d["rows"][0]["persistence"].update(production_authorized=True),
                                       lambda d:d["rows"][0]["persistence"]["receipt_sha256"].update(verify="invalid"),
                                       lambda d:d["rows"][0]["persistence"]["receipt_sha256"].update(dossier="9"*64),
                                       lambda d:d["rows"][0]["persistence"]["receipt_sha256"].update(intervention="9"*64),
                                       lambda d:d["rows"][0]["persistence"]["receipt_sha256"].pop("admission"),
                                       lambda d:d["rows"][0]["diagnostic"]["invocations"][0].update(prompt_tokens=999),
                                       lambda d:d["rows"][0]["diagnostic"]["invocations"][0].update(retry_count=2),
                                       lambda d:d["rows"][0]["diagnostic"]["invocations"][0].update(request_bytes=True),
                                       lambda d:d["rows"][0]["diagnostic"]["invocations"][0].update(ttft_ms=2001),
                                       lambda d:d["rows"][0]["diagnostic"]["invocations"][0].update(provider_identity_attested=True),
                                       lambda d:d["rows"][0]["diagnostic"]["invocations"][0].pop("usage_source"),
                                       lambda d:d["rows"][0]["diagnostic"]["invocations"][1].update(model="fixture-analyst"),
                                       lambda d:d["rows"][0]["diagnostic"].update(root_cause="UNPROVEN_CAUSE"),
                                       lambda d:d["rows"][0]["diagnostic"].update(state="DISPUTED"),
                                       lambda d:d["rows"][0].update(worker_action_verified=True),
                                       lambda d:d["rows"][0].update(learn_eligible=True),
                                       lambda d:d["rows"][0]["intervention"].update(sha256="invalid"),
                                       lambda d:d["rows"][0]["potential_impact"].update(measured_business_impact=True),
                                       lambda d:d["rows"][0]["potential_impact"].update(historical_topology_attested=True),
                                       lambda d:d["rows"][0]["potential_impact"].update(causality_established=True),
                                       lambda d:d["rows"][0]["potential_impact"].update(node_count_including_root=7),
                                       lambda d:d["rows"][0]["potential_impact"]["depth_counts"][1].update(depth=0),
                                       lambda d:d["rows"][0]["business_context"].update(observed_outage_established=True),
                                       lambda d:d["rows"][0]["business_context"].update(production_authorized=True),
                                       lambda d:d["rows"][0]["business_context"].update(causality_established=True),
                                       lambda d:d["rows"][0]["business_context"].update(root="NODE-CI-FOREIGN"),
                                       lambda d:d["rows"][0]["business_context"]["groups"].pop("users"),
                                       lambda d:d["rows"][0]["business_context"]["groups"]["applications"].append(d["rows"][0]["business_context"]["groups"]["applications"][0])):
                            mutation[0]=change
                            button.click()
                            expect(state).to_contain_text("UNKNOWN / DENY")
                            expect(panel).to_be_empty()
                            expect(panel).to_be_hidden()
                        mutation[0]=lambda d:d["rows"][0]["diagnostic"]["invocations"][0].update(total_tokens=None,prompt_tokens=None,completion_tokens=None)
                        button.click()
                        expect(panel).to_be_visible()
                        expect(cards.first).to_contain_text("Tokens unavailable · VALIDATED")
                        mutation[0]=lambda d:d["rows"][0].pop("persistence")
                        button.click()
                        expect(panel).to_be_visible()
                        expect(persistence).to_contain_text("Guarded dossiers: 1 / 2 selected")
                        expect(cards.first).to_contain_text("Persistence receipt details unavailable.")
                        mutation[0]=None
                        button.click()
                        expect(panel).to_be_visible()
                        expect(persistence).to_contain_text("Guarded dossiers: 2 / 2 selected")
                        refresh.click()
                        expect(panel).to_be_empty()
                        expect(panel).to_be_hidden()
                        expect(select.locator("option")).to_have_count(0)
                        expect(button).to_be_disabled()
                        self.assertFalse(errors,errors)
                        if capture_dir:
                            (out/"receipt.json").write_text(json.dumps({
                                "classification":"GAMMA_COMPARISON_DESKTOP_HTTP_FIXTURE_ONLY",
                                "result":"PASS","source_sha":os.getenv("GITHUB_SHA"),
                                "workflow_run_id":os.getenv("GITHUB_RUN_ID"),
                                "viewport":[1920,1080],"capture":capture.name,
                                "capture_sha256":capture_sha,"diagnostic_capture":diagnostic_capture.name,
                                "diagnostic_capture_sha256":diagnostic_sha,"synthetic_http_responses":True,
                                "runtime_qualified":False,"production_authorized":False
                            },indent=2)+"\n")

                    finally:browser.close()
            finally:http.shutdown();thread.join(5)

if __name__=="__main__":unittest.main()
