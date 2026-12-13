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
            response["proof_scope"]=dict(tenant="synthetic-demo",run_id=ids[0],incident_id="INC-1",target="NODE-CI-ROOT",
                                         tenant_acl_qualified=False,operational_decision="DENY",verified_ids=["E1"])
            context = fixture()
            target = "NODE-CI-ROOT"
            context.update(root=target, tenant_acl_qualified=False)
            for row in context["timeline"]:
                row["resource"] = target
            bound = dict(tenant=context["tenant"], run_id=ids[0], incident_id=context["incident_id"],
                         evidence_id="E1", payload_hash="a"*64)
            decision["observed_evidence"] = [bound]
            citation = "REF-"+"a"*64
            past = "RUN-"+"D"*16
            decision["analyst"] = dict(verdict="SELECT_CANDIDATE", candidate_id="LAB-1",
                                       evidence_ids=["E1"], reference_ids=[citation])
            decision["learned_references"] = [dict(reference_id="LEARN-"+"a"*64, citation_id=citation,
                run_id=past, sha256="d"*64, resource=target, observed_evidence=False, version=1,
                model_reviews={"ANALYST":"APPLICABLE_CHECK"})]
            frozen = dict(production_authorized=False, operational_decision="DENY")
            action = dict(**frozen, classification="SYNTHETIC_LAB_ACTION_RECEIPT", status="SIMULATED",
                          receipt_id="ACT-"+"a"*32, executed_on_host=False, completed_at="2026-01-01T10:01:00Z",
                          binding=dict(run_id=ids[0], workflow_id=ids[0], context_sha256="b"*64,
                                       receipt_sha256="c"*64, lab_action=dict(action="RESET_LAB_HTTP_DELAY",resource=target)))
            worker = dict(**frozen, classification="V3_E17_WORKER_RECEIPT_READBACK",run_id=ids[0],
                          core_business_stages_qualified=False,activities_completed=1,history_events=8,
                          action_receipt=action,action_receipt_sha256="a"*64)
            verify = dict(**frozen,classification="SYNTHETIC_LAB_VERIFY",original_run_id=ids[0],
                          comparison_run_id=ids[1],action_receipt_id=action["receipt_id"],
                          action_receipt_sha256="a"*64,causality_established=False,status="RECOVERED",
                          original_evidence=[dict(bound)],comparison_evidence=[dict(evidence_id="E8",payload_hash="f"*64)],
                          measurements=dict(**frozen,classification="MEASURED_LAB_RECOVERY_COMPARISON",
                            causality_established=False, baseline_ms=10, incident_ms=95, recovery_ms=10, within_baseline_tolerance=True))
            recovery = dict(**frozen,classification="SYNTHETIC_GAMMA_E17_VERIFIED_READBACK",tenant_acl_qualified=False,
                            core_business_stages_qualified=False,worker=worker,verification=verify)
            calls = []
            def route(r):
                if r.request.url.endswith("/api/v1/ai-decision"):
                    calls.append(r.request.post_data_json)
                    r.fulfill(json=response)
                elif r.request.url.endswith("/api/v1/ai-telemetry"):
                    r.fulfill(json=data)
                elif "enterprise-context?" in r.request.url:
                    r.fulfill(json=context)
                elif "/api/v1/e17/recovery?" in r.request.url:
                    r.fulfill(json=recovery)
                elif r.request.url=="http://127.0.0.1/operator.html":
                    r.fulfill(content_type="text/html; charset=utf-8",body=PAGE.read_bytes())
                else:
                    r.fulfill(status=404)
            page.route("**/*",route)
            page.goto("http://127.0.0.1/operator.html")
            page.fill("#enterprise-run-id",ids[0])
            page.click("#enterprise-open-run")
            index = page.locator("#incident-proof-index")
            expect(index).to_contain_text("7 preuve")
            expect(index).to_contain_text("Aucune comparaison")
            index.locator("summary").click()
            index.get_by_text("E1 · metric:lab", exact=True).click()
            expect(page.locator("#timeline-signals li:target")).to_contain_text("Evidence E1 ")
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
            self.assertEqual(calls, [dict(review_id=review["review_id"], run_ids=ids, selected_run_id=ids[0])])
            expect(index).to_contain_text(review["review_id"])
            expect(index).to_contain_text(past)
            index.get_by_text(review["review_id"], exact=False).click()
            expect(page.locator("#ai-decision-result:target")).to_contain_text("E1")
            page.fill("#e17-original",ids[0])
            page.fill("#e17-comparison",ids[1])
            page.click("#e17-read")
            expect(index).to_contain_text("RECOVERED · "+ids[1]+" · comparaison de "+ids[0])
            index.get_by_text("RECOVERED ·", exact=False).click()
            expect(page.locator("#e17-proof:target")).to_contain_text("Comparison: "+ids[1])
            if os.getenv("GAMMA_TRIAGE_CAPTURES"):
                for width, height in ((1440,900),(1600,1000),(1920,1080)):
                    page.set_viewport_size(dict(width=width,height=height))
                    self.assertTrue(index.evaluate("el=>el.scrollWidth<=el.clientWidth+1"))
                    index.screenshot(path=folder / f"incident-proof-fixture-{width}.png")
            # Keep the older linked readers empty even across a round trip to a second incident.
            original_context = context.copy()
            context.update(run_id="RUN-"+"C"*16,incident_id="INC-2")
            page.fill("#enterprise-run-id",context["run_id"])
            page.click("#enterprise-open-run")
            expect(index).to_contain_text("INC-2")
            expect(index).not_to_contain_text(review["review_id"])
            expect(index).not_to_contain_text(past)
            expect(index).not_to_contain_text(ids[1])
            expect(page.locator("#ai-decision-result")).to_be_empty()
            expect(page.locator("#e17-proof")).to_be_empty()
            context.update(original_context)
            page.fill("#enterprise-run-id",ids[0])
            page.click("#enterprise-open-run")
            expect(index).to_contain_text("INC-1")
            expect(index).to_contain_text("Aucun avis rattaché")
            expect(index).to_contain_text("Aucune comparaison")
            button.click()
            expect(index).to_contain_text(review["review_id"])
            verify["original_evidence"][0]["tenant"]="different"
            page.click("#e17-read")
            expect(page.locator("#e17-state")).to_contain_text("not verified")
            expect(index).to_contain_text("Aucune comparaison")
            expect(page.locator("#e17-proof")).to_be_empty()
            for field, foreign in (("tenant","different"),("run_id",ids[1]),("incident_id","INC-OTHER"),("payload_hash","f"*64)):
                valid = bound[field]
                bound[field] = foreign
                with page.expect_response("**/api/v1/ai-decision"):
                    button.click()
                expect(page.locator("#ai-decision-state")).to_contain_text("unverified")
                expect(index).not_to_contain_text(review["review_id"])
                expect(index).not_to_contain_text(past)
                expect(page.locator("#ai-decision-result")).to_be_empty()
                bound[field] = valid
            server_scope=response.pop("proof_scope")
            button.click()
            expect(page.locator("#ai-decision-state")).to_contain_text("unverified")
            expect(index).not_to_contain_text(review["review_id"])
            response["proof_scope"]=server_scope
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
            expect(index).to_contain_text("Aucun reçu rattaché")
            data.update(original)
            critic["validated"]=2
            page.click("#ai-telemetry-read")
            expect(page.locator("#ai-telemetry-state")).to_contain_text("unverified")
            expect(panel).to_be_empty()
            expect(button).to_have_count(0)
            page.click("#gamma-dossiers-open")
            expect(page.locator("#gamma-dossiers")).to_be_visible()
            expect(index).to_be_empty()
            expect(page.locator("#timeline-signals")).to_be_empty()
            page.locator("#gamma-dossiers [data-exit]").click()
            expect(page.locator("#gamma-dossiers #surface")).to_be_empty()
            expect(index).to_be_empty()
            context["tenant"]="different"
            page.fill("#enterprise-run-id",ids[0])
            page.click("#enterprise-open-run")
            expect(page.locator("#enterprise-result")).to_contain_text("unavailable")
            expect(index).to_be_empty()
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
            panel = page.locator("#signal-triage")
            for width,height in [(1440,900),(1600,1000),(1920,1080)]:
                page.set_viewport_size(dict(width=width,height=height))
                page.fill("#enterprise-run-id",data["run_id"])
                page.click("#enterprise-open-run")
                expect(panel.locator("strong")).to_have_text(["7","1","5","1"])
                expect(panel).to_contain_text("Deployment 4")
                for tick in (2,3,6):
                    expect(panel).not_to_contain_text(f"Deployment {tick}")
                expect(panel.locator("details a")).to_have_count(7)
                chart = panel.locator("#signal-explorer")
                expect(chart.locator("a")).to_have_count(7)
                expect(chart).to_contain_text("intervalle 91 s")
                chart.locator("select").select_option("log:lab")
                expect(chart).to_contain_text("+60 s")
                expect(chart.locator("a")).to_have_count(1)
                chart.locator("a").click()
                expect(page.locator("#timeline-signals li:target")).to_contain_text("Evidence E3")
                chart.locator("select").select_option("")
                expect(chart.get_by_text("Sans date",exact=True)).to_have_count(2)
                self.assertTrue(panel.evaluate("el=>el.clientWidth>0 && el.scrollWidth<=el.clientWidth"))
                if os.getenv("GAMMA_TRIAGE_CAPTURES"):
                    folder = Path(os.environ["GAMMA_TRIAGE_CAPTURES"])
                    folder.mkdir(parents=True,exist_ok=True)
                    panel.screenshot(path=folder / f"triage-fixture-{width}.png")
                panel.locator("select").first.select_option("300")
                expect(panel.locator("strong")).to_have_text(["7","1","4","1"])
                panel.locator("select").first.select_option("30")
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
