"""Real packaged GAMMA browser gate; no intercepted or fabricated responses."""
import json
import re
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

ORIGIN = "http://127.0.0.1:18080"

def modeled_readback(page, run, scenario, root):
    response = page.request.get(ORIGIN + "/api/v1/enterprise-context?run_id=" + run)
    assert response.ok, response.status
    data = response.json()
    assert data["run_id"] == run and data["root"] == root
    assert data["production_authorized"] is False and data["operational_decision"] == "DENY"
    assert data["observed_outage_established"] is False and data["causality_established"] is False
    binding, = data["scenario_bindings"]
    assert binding["scenario_id"] == scenario and binding["tick"] == 7
    assert binding["state"] == "COMPLETE_MODELED_WINDOW" and len(binding["phases"]) == 4
    assert not binding["missing_phases"] and binding["action_authorized"] is False
    assert binding["measurement_performed"] is False and binding["worker_submission"] is None
    refs = sorted(({"evidence_id": row["evidence_id"], "payload_hash": row["payload_hash"]}
                   for row in data["timeline"]), key=lambda row: row["evidence_id"])
    assert len(refs) == len({row["evidence_id"] for row in refs}) == 4
    return {"run_id": run, "incident_id": data["incident_id"], "scenario": scenario,
            "root": root, "evidence": refs, "binding_sha256": binding["binding_sha256"]}

def replay(out, original):
    out.mkdir(parents=True, exist_ok=True)
    expected = json.loads(original.read_text())["modeled"]
    assert len(expected) == 2 and len({row["run_id"] for row in expected}) == 2
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": 1600, "height": 1000})
            page.goto(ORIGIN, wait_until="domcontentloaded")
            for row in expected:
                page.locator("#enterprise-run-id").fill(row["run_id"])
                page.locator("#enterprise-open-run").click()
                expect(page.locator("#enterprise-result")).to_contain_text(row["binding_sha256"], timeout=30000)
                assert modeled_readback(page, row["run_id"], row["scenario"], row["root"]) == row
                page.locator("#enterprise-workbench").screenshot(path=str(out / (row["scenario"] + "-replay.png")))
        finally:
            browser.close()
    (out / "modeled-replay.json").write_text(json.dumps(expected, sort_keys=True))
    print("PASS packaged modeled incident readback after restart")

def main(out):
    out.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 1600, "height": 1000})
        context.tracing.start(screenshots=True, snapshots=True, sources=False)
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        def click_api(button, path):
            with page.expect_response(lambda r: r.url.startswith(ORIGIN + path), timeout=30000) as pending:
                page.locator(button).click()
            response = pending.value
            assert response.ok, (path, response.status)
            return response.json()
        try:
            page.goto(ORIGIN, wait_until="domcontentloaded")
            expect(page.locator("#dynamic-hitl-approve")).to_be_disabled()
            publication = click_api("#create-dynamic", "/api/v1/ingest/create")
            run = publication["core"]["run"]["run_id"]
            assert re.fullmatch(r"RUN-[A-F0-9]{16}", run)
            expect(page.locator("#dynamic-result")).to_contain_text(run)
            for evidence in publication["stored_evidence"]:
                expect(page.locator("#dynamic-result")).to_contain_text(evidence["payload_hash"])
            decisions = []
            for approved, expected in [(True, "SIMULATE_ONLY"), (False, "DENY")]:
                pending = click_api("#dynamic-hitl-request", "/api/v1/hitl/dynamic/request")
                result = click_api("#dynamic-hitl-approve" if approved else "#dynamic-hitl-deny", "/api/v1/hitl/dynamic/decide")
                assert result["run_id"] == run and result["decision"] == expected
                assert result["production_authorized"] is False and result["executed_on_host"] is False
                expect(page.locator("#dynamic-hitl-result")).to_contain_text(expected + " — " + run)
                replay = page.request.post(ORIGIN + "/api/v1/hitl/dynamic/decide", headers={"Origin": ORIGIN}, data={"run_id":run,"request_id":pending["request_id"],"approved":approved})
                assert replay.ok and replay.json()["decision"] == "DENY"
                decisions.append(expected)
            page.screenshot(path=str(out / "gamma-hitl.png"), full_page=True)
            page.locator("#clear").click()
            expect(page.locator("#dynamic-result")).to_have_text("UNKNOWN / DENY")
            expect(page.locator("#dynamic-hitl-approve")).to_be_disabled()
            page.locator("#e17-original").fill(run)
            page.locator("#e17-comparison").fill(run)
            page.locator("#e17-read").click()
            expect(page.locator("#e17-state")).to_contain_text("UNKNOWN / DENY")
            expect(page.locator("#e17-measures")).to_be_hidden()
            modeled = []
            page.locator("#discovery-load").click()
            expect(page.locator("#discovery-coverage")).to_contain_text("24/24 modeled scenario links")
            for domain, scenario, root in (
                ("cache", "CACHE_EVICTION", "NODE-CI-ENT-CACHE-PAY"),
                ("virtualization", "ESXI_HOST_DOWN", "NODE-CI-ENT-ESXI-PAR"),
            ):
                page.locator("#discovery-domain").select_option(domain)
                page.locator("#discovery-tick").fill("7")
                with page.expect_response(lambda r: r.url == ORIGIN + "/api/v1/ingest/create", timeout=30000) as pending:
                    page.get_by_role("button", name="Create modeled incident " + scenario, exact=True).click()
                response = pending.value
                assert response.ok, response.status
                receipt = response.json()
                rid = receipt["core"]["run"]["run_id"]
                assert re.fullmatch(r"RUN-[A-F0-9]{16}", rid)
                assert receipt["production_authorized"] is False and receipt["core"]["run"]["mode"] == "DEMO"
                expect(page.locator("#dynamic-result")).to_contain_text(rid)
                expect(page.locator("#dynamic-result")).to_contain_text("MODEL_GENERATED")
                page.locator("#load-enterprise").click()
                proof = modeled_readback(page, rid, scenario, root)
                assert proof["incident_id"] == receipt["core"]["run"]["incident_id"]
                assert proof["evidence"] == sorted(receipt["stored_evidence"], key=lambda row: row["evidence_id"])
                expect(page.locator("#enterprise-result")).to_contain_text(proof["binding_sha256"], timeout=30000)
                page.locator("#enterprise-workbench").screenshot(path=str(out / (scenario + "-created.png")))
                modeled.append(proof)
            assert len({row["run_id"] for row in modeled}) == 2
            assert not errors, errors
            report = {"classification":"PACKAGED_GAMMA_CHROMIUM", "result":"PASS","run_id":run,"decisions":decisions,"modeled":modeled,"e17":"NOT_RUN","production_authorized":False}
            (out / "browser.json").write_text(json.dumps(report, sort_keys=True))
            print(json.dumps(report, sort_keys=True))
        finally:
            context.tracing.stop(path=str(out / "trace.zip"))
            browser.close()

if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[2] == "replay":
        replay(Path(sys.argv[1]), Path(sys.argv[3]))
    elif len(sys.argv) == 2:
        main(Path(sys.argv[1]))
    else:
        raise SystemExit("invalid browser gate arguments")
