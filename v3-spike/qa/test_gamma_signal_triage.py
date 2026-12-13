"""Offline Playwright regression for the GAMMA enterprise-context journey."""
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
            panel = page.locator("#signal-triage")
            for width,height in [(1440,900),(1600,1000),(1920,1080)]:
                page.set_viewport_size(dict(width=width,height=height))
                page.fill("#enterprise-run-id",data["run_id"])
                page.click("#enterprise-open-run")
                expect(panel.locator("strong")).to_have_text(["7","1","5","1"])
                expect(panel).to_contain_text("Deployment 4")
                for tick in (2,3,6):
                    expect(panel).not_to_contain_text(f"Deployment {tick}")
                expect(panel.locator("a")).to_have_count(7)
                self.assertTrue(panel.evaluate("el=>el.clientWidth>0 && el.scrollWidth<=el.clientWidth"))
                if os.getenv("GAMMA_TRIAGE_CAPTURES"):
                    folder = Path(os.environ["GAMMA_TRIAGE_CAPTURES"])
                    folder.mkdir(parents=True,exist_ok=True)
                    panel.screenshot(path=folder / f"triage-fixture-{width}.png")
                panel.locator("select").select_option("300")
                expect(panel.locator("strong")).to_have_text(["7","1","4","1"])
                panel.locator("select").select_option("30")
                expect(panel.locator("strong")).to_have_text(["7","1","6","0"])
                panel.locator("summary").first.click()
                panel.locator("a").first.click()
                expect(page.locator("#timeline-signals li:target")).to_contain_text("Evidence E1")
                expect(page.locator("#timeline-signals b")).to_have_count(0)
                page.fill("#enterprise-run-id","")
                page.click("#enterprise-open-run")
                expect(panel).to_be_empty()
            data["timeline"].append(data["timeline"][0])
            page.fill("#enterprise-run-id",data["run_id"])
            page.click("#enterprise-open-run")
            expect(page.locator("#timeline-state")).to_contain_text("invalid")
            expect(panel).to_be_empty()
            self.assertEqual(errors,[])
            browser.close()


if __name__ == "__main__":
    unittest.main()
