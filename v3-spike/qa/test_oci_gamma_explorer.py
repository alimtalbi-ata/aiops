"""Targeted offline port qualification: donor health test + fixed-axis explorer only."""
from pathlib import Path
import unittest
from playwright.sync_api import sync_playwright, expect
import os

PAGE = Path(__file__).resolve().parents[1] / "vertical" / "operator.html"


def fixture():
    def signal(i, second, source="metric:lab", app="PAY"):
        row = dict(resource="DB", application_id=app, event_id="EV1", source=source,
                   evidence_id=f"E{i}", payload_hash="a"*64, message="<b>latency</b>")
        if second is not None:
            row["occurred_at"] = f"2026-01-01T10:{second//60:02}:{second%60:02}Z"
        return row

    def change(tick, app):
        return dict(kind="CHANGE", tenant="synthetic-demo", id=f"C{tick}", scope=[app],
                    valid_from_tick=tick, source=dict(logical_tick=tick),
                    title=f"Deployment {tick}", observed_evidence=False,
                    production_authorized=False, provenance="MODEL_GENERATED_LIFECYCLE_REFERENCE")

    return dict(classification="SYNTHETIC_ENTERPRISE_CONTEXT_E1", tenant="synthetic-demo",
                run_id="RUN-"+"A"*16, incident_id="INC-1", root="DB", production_authorized=False,
                operational_decision="DENY", observed_outage_established=False, causality_established=False,
                potential_exposure=dict(applications=[dict(node_id="PAY", name="Payments")]),
                reported_user_ids=["U1"], document_references=[],
                document_history=dict(state="HISTORICAL_LOGICAL_VERSION", logical_tick=5),
                lifecycle_references=[change(4,"PAY"),change(6,"PAY"),change(3,"CRM"),
                                      dict(change(2,"PAY"),tenant="other")],
                timeline=[signal(1,0),signal(2,0),signal(3,60,"log:lab"),signal(4,91),
                          signal(5,None),signal(6,None),signal(7,0,app="HR")])


class Triage(unittest.TestCase):
    def test_health(self):
        ids = ["RUN-"+s*16 for s in "AB"]
        group = dict(role="ANALYST", model="local", prompt_version="E25_V4",
                     invocations=1, validated=1, usage_reported_count=1, prompt_tokens=4,
                     completion_tokens=2, total_tokens=6, reported_partial_total_tokens=6,
                     latency_p50_ms=12, latency_p95_ms=12, cost=None, ttft_ms=None)
        critic = dict(group, role="CRITIC", validated=0, usage_reported_count=0,
                      prompt_tokens=None, completion_tokens=None, total_tokens=None,
                      reported_partial_total_tokens=None)
        data = dict(classification="SYNTHETIC_GAMMA_AI_TELEMETRY_E26",
                    production_authorized=False, operational_decision="DENY", tenant_acl_qualified=False,
                    run_ids=ids, state="AVAILABLE", review_count=1, invocation_count=2,
                    groups=[group,critic], reviews=[dict(review_id="AI-"+"a"*32,run_ids=ids,
                    state="UNKNOWN", context_sha256="b"*64,receipt_sha256="c"*64,
                    recorded_at="2026-01-01T10:00:00Z")])
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
            page = browser.new_page()
            review = data["reviews"][0]
            denied = dict(production_authorized=False, operational_decision="DENY", action_authorized=False)
            decision = dict(review, **denied, classification="SYNTHETIC_AI_DECISION_HANDOFF",
                            observed_evidence=[], analyst=None, critic=None, learned_references=[])
            response = dict(**denied, classification="SYNTHETIC_GAMMA_AI_DECISION_READBACK",
                            review_id=review["review_id"], receipt_sha256=review["receipt_sha256"],
                            decision_sha256="d"*64, run_ids=ids, decision=decision,
                            inference_performed=False, tenant_acl_qualified=False)
            calls = []
            def route(r):
                if r.request.url.endswith("/api/v1/ai-decision"):
                    calls.append(r.request.post_data_json)
                    r.fulfill(json=response)
                elif r.request.url.endswith("/api/v1/ai-telemetry"):
                    r.fulfill(json=data)
                elif r.request.url=="http://127.0.0.1/operator.html":
                    r.fulfill(content_type="text/html; charset=utf-8",body=PAGE.read_bytes())
                else:
                    r.fulfill(status=404)
            page.route("**/*",route)
            page.goto("http://127.0.0.1/operator.html")
            page.fill("#ai-telemetry-runs"," ".join(ids))
            panel = page.locator("#ai-review-health")
            page.click("#ai-telemetry-read")
            expect(panel.locator("strong")).to_have_text(["1/2","1/2","1","0"])
            expect(panel.locator("tbody tr").first).to_contain_text("CRITIC")
            expect(panel).to_contain_text("usage incomplet")
            expect(panel).to_contain_text("moins de 20")
            if os.getenv("GAMMA_TRIAGE_CAPTURES"):
                folder = Path(os.environ["GAMMA_TRIAGE_CAPTURES"])
                folder.mkdir(parents=True,exist_ok=True)
                panel.screenshot(path=folder / "ai-health-fixture.png")
            # Match both installed capacity readers; the verdict describes the button.
            button = page.get_by_role("button", name="Read decision "+review["review_id"], exact=True)
            expect(button).to_have_accessible_description("UNKNOWN")
            button.click()
            expect(page.locator("#ai-decision-state")).to_contain_text("Persisted decision verified")
            self.assertEqual(calls, [dict(review_id=review["review_id"], run_ids=ids)])
            response["run_ids"] = [ids[0], "RUN-"+"C"*16]
            button.click()
            expect(page.locator("#ai-decision-state")).to_contain_text("unverified")
            expect(page.locator("#ai-decision-result")).to_be_empty()
            # No receipts must also clear a previously validated decision.
            response["run_ids"] = ids
            button.click()
            expect(page.locator("#ai-decision-state")).to_contain_text("Persisted decision verified")
            count = len(calls)
            original = data.copy()
            data.update(state="NO_RECEIPTS", review_count=0, invocation_count=0, groups=[], reviews=[])
            page.click("#ai-telemetry-read")
            expect(page.locator("#ai-telemetry-state")).to_have_text("NO_RECEIPTS / DENY")
            expect(page.locator("#ai-decision-list")).to_be_empty()
            expect(page.locator("#ai-decision-result")).to_be_empty()
            expect(panel).to_be_empty()
            self.assertEqual(len(calls), count)
            data.update(original)
            critic["validated"]=2
            page.click("#ai-telemetry-read")
            expect(page.locator("#ai-telemetry-state")).to_contain_text("unverified")
            expect(panel).to_be_empty()
            expect(button).to_have_count(0)
            browser.close()

    def test_journey(self):
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
            page = browser.new_page()
            errors = []
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            data = fixture()
            def route(request):
                url = request.request.url
                if "enterprise-context?" in url:
                    request.fulfill(json=data)
                elif url == "http://localhost/operator.html":
                    request.fulfill(content_type="text/html; charset=utf-8", body=PAGE.read_bytes())
                else:
                    request.fulfill(status=404)
            page.route("**/*",route)
            page.goto("http://localhost/operator.html")
            panel = page.locator("#signal-explorer")
            for width,height in [(1440,900),(1600,1000),(1920,1080)]:
                page.set_viewport_size(dict(width=width,height=height))
                page.fill("#enterprise-run-id",data["run_id"])
                page.click("#enterprise-open-run")
                triage = page.locator("#signal-triage")
                expect(triage.locator("strong")).to_have_text(["7","1","5","1"])
                expect(triage).to_contain_text("Deployment 4")
                for tick in (2,3,6):
                    expect(triage).not_to_contain_text(f"Deployment {tick}")
                triage.locator("select").select_option("300")
                expect(triage.locator("strong")).to_have_text(["7","1","4","1"])
                triage.locator("select").select_option("30")
                expect(triage.locator("strong")).to_have_text(["7","1","6","0"])
                triage.locator("select").select_option("60")
                triage.locator("summary").first.click()
                triage.locator("a").first.click()
                expect(page.locator("#timeline-signals li:target")).to_contain_text("Evidence E1")
                self.assertTrue(triage.evaluate("el=>el.clientWidth>0 && el.scrollWidth<=el.clientWidth"))
                expect(panel.locator("a")).to_have_count(7)
                expect(panel).to_contain_text("intervalle 91 s")
                panel.locator("select").select_option("log:lab")
                expect(panel).to_contain_text("+60 s")
                expect(panel).to_contain_text("intervalle 91 s")
                expect(panel.locator("a")).to_have_count(1)
                panel.locator("a").click()
                expect(page.locator("#timeline-signals li:target")).to_contain_text("Evidence E3")
                panel.locator("select").select_option("")
                expect(panel.get_by_text("Sans date",exact=True)).to_have_count(2)
                self.assertTrue(panel.evaluate("el=>el.clientWidth>0 && el.scrollWidth<=el.clientWidth"))
                if os.getenv("GAMMA_TRIAGE_CAPTURES"):
                    folder = Path(os.environ["GAMMA_TRIAGE_CAPTURES"])
                    folder.mkdir(parents=True,exist_ok=True)
                    panel.screenshot(path=folder / f"explorer-fixture-{width}.png")
                    triage.screenshot(path=folder / f"triage-fixture-{width}.png")
                expect(page.locator("#timeline-signals b")).to_have_count(0)
                page.fill("#enterprise-run-id","")
                page.click("#enterprise-open-run")
                expect(panel).to_be_empty()
                expect(triage).to_be_empty()
            data["timeline"].append(data["timeline"][0])
            page.fill("#enterprise-run-id",data["run_id"])
            page.click("#enterprise-open-run")
            expect(page.locator("#timeline-state")).to_contain_text("invalid")
            expect(panel).to_be_empty()
            expect(triage).to_be_empty()
            self.assertEqual(errors,[])
            browser.close()


if __name__ == "__main__":
    unittest.main()
