"""Chromium desktop qualification of the optional offline ONTAP timeline."""
import json
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

HERE = Path(__file__).resolve().parent
RECEIPT = HERE / "ui_synthetic_source_only_receipt.json"
PAGE = HERE / "observed_source_timeline.html"
CATALOG = HERE / "index.html"
BUNDLE = HERE / "ui_synthetic_ontap_operator_bundle.json"
OUT = HERE / "timeline-screenshots"


def main():
    if not RECEIPT.is_file():
        raise RuntimeError("run make_synthetic_timeline_fixture.py first")
    OUT.mkdir(exist_ok=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        for width, height in ((1920, 1080), (1600, 1000), (1440, 900)):
            page = browser.new_page(viewport={"width": width, "height": height})
            print(f"Qualifying {width}x{height}: {PAGE}", flush=True)
            page.on("pageerror", lambda error: print("JS_ERROR:", error, flush=True))
            page.on("console", lambda msg: print("CONSOLE:", msg.type, msg.text, flush=True))
            page.goto(CATALOG.as_uri())
            expect(page.get_by_role("heading", name="Catalogue des démonstrations")).to_be_visible()
            assert page.locator("body").evaluate("(e) => e.scrollWidth <= window.innerWidth")
            page.screenshot(path=str(OUT / f"catalog-{width}x{height}.png"), full_page=True)
            page.get_by_role("link", name="Ouvrir la chronologie ONTAP").click()
            expect(page).to_have_url(PAGE.as_uri())
            page.locator("#bundle-file").set_input_files(str(BUNDLE))
            page.locator("#content").wait_for(state="visible")
            try:
                expect(page.locator("#symptoms .metric")).to_have_count(3)
            except AssertionError:
                print(json.dumps(page.evaluate("""() => ({
                    url: location.href,
                    error: document.getElementById('error').textContent,
                    symptoms_status: document.getElementById('symptoms-status').textContent,
                    content_hidden: document.getElementById('content').hidden,
                    generation: loadGeneration,
                    presentation_loaded: currentPresentation !== null,
                    symptoms_loaded: currentSymptoms !== null,
                    phase_count: document.querySelectorAll('.phase').length,
                    metric_count: document.querySelectorAll('#symptoms .metric').length
                })"""), ensure_ascii=False, indent=2), flush=True)
                page.screenshot(path=str(OUT / f"failure-{width}x{height}.png"), full_page=True)
                raise
            assert "synthétique" in page.locator("#symptoms-status").inner_text()
            assert "1 / 2" in page.locator("#symptoms").inner_text()
            assert page.locator("#symptoms .path-track").count() == 3
            assert page.locator("#symptoms .path-segment.active").count() == 5
            assert page.locator("#symptoms .path-segment.lost").count() == 1
            assert page.locator(".phase").count() == 3
            assert page.locator(".flag").count() == 8
            comparison = page.locator('#source-comparison')
            assert 'Empreintes SHA-256 distinctes : 3 / 3' in comparison.inner_text()
            assert comparison.inner_text().count('empreinte différente') == 2
            assert page.locator("#error").inner_text() == ""
            assert page.locator("body").evaluate(
                "(e) => e.scrollWidth <= window.innerWidth"
            ), "horizontal overflow"
            assert page.locator(".phase").all_inner_texts()[0].find("BASELINE") >= 0
            assert page.locator(".phase").all_inner_texts()[2].find("RESTORED") >= 0
            # Exercise the actual operator walkthrough, not just static markup.
            page.locator('.phase[data-phase="DEGRADED"] button').click()
            assert page.locator('.phase[aria-current="step"]').count() == 1
            assert 'impact sur les applications reste à établir' in page.locator('#phase-focus').inner_text()
            assert '1 chemin(s) actif(s) sur 2' in page.locator('#phase-focus').inner_text()
            page.locator('.phase[data-phase="RESTORED"] button').click()
            assert page.locator('.phase[aria-current="step"]').count() == 1
            assert 'retour effectif du service' in page.locator('#phase-focus').inner_text()
            assert '2 chemin(s) actif(s) sur 2' in page.locator('#phase-focus').inner_text()
            assert page.locator('#fixture-warning').is_visible()
            page.screenshot(path=str(OUT / f"ontap-{width}x{height}.png"), full_page=True)
            # A manual reload of the same simulator file must remain possible.
            bundle_data = json.loads(BUNDLE.read_text(encoding="utf-8"))
            # Force both completion orders for two imports on the same receipt.
            page.evaluate("""
                async symptoms => {
                    const delayed = () => {
                        let finish;
                        const text = new Promise(resolve => { finish = resolve; });
                        const task = loadSymptoms({target: {files: [{size: 100, text: () => text}]}});
                        return {finish, task};
                    };
                    const first = delayed();
                    await loadSymptoms(null, {});
                    first.finish(JSON.stringify(symptoms));
                    await first.task;
                    if ($("symptoms").children.length || !$("symptoms-status").textContent.includes("Impossible"))
                        throw Error("Earlier telemetry replaced the latest rejection");
                    const second = delayed();
                    await loadSymptoms(null, symptoms);
                    second.finish("invalid JSON");
                    await second.task;
                    if ($("symptoms").children.length !== 3 || !$("symptoms-status").textContent.includes("synthétique"))
                        throw Error("Earlier failure replaced the latest telemetry");
                }
            """, bundle_data["symptoms"])
            manual_symptoms = HERE / "ui_synthetic_manual_symptoms.json"
            manual_symptoms.write_text(json.dumps(bundle_data["symptoms"]), encoding="utf-8")
            try:
                page.locator("#receipt").set_input_files(str(RECEIPT))
                assert page.locator("#symptoms .metric").count() == 0
                page.locator("#symptoms-file").set_input_files(str(manual_symptoms))
                expect(page.locator("#symptoms-status")).to_contain_text("Impossible")
                assert page.locator("#symptoms .metric").count() == 0, "foreign Run must not attach"
                # Restore matching receipt through the complete bundle.
                page.locator("#bundle-file").set_input_files(str(BUNDLE))
                expect(page.locator("#symptoms .metric")).to_have_count(3)
            finally:
                manual_symptoms.unlink(missing_ok=True)
            # Re-selecting the exact same bundle must still trigger a fresh load.
            # Guard the file-input reset introduced after the local PASS.
            page.locator("#bundle-file").set_input_files(str(BUNDLE))
            expect(page.locator("#symptoms .metric")).to_have_count(3)
            expect(page.locator("#symptoms-status")).to_contain_text("synthétique")
            assert page.locator("#error").inner_text() == ""
            # Invalid manual symptom import must remove selected-phase metrics.
            page.locator('.phase[data-phase="DEGRADED"] button').click()
            assert "1 chemin(s) actif(s)" in page.locator("#phase-focus").inner_text()
            malformed_symptoms = HERE / "ui_synthetic_invalid_symptoms.json"
            malformed_symptoms.write_text(json.dumps({"schema": "forged"}), encoding="utf-8")
            try:
                page.locator("#symptoms-file").set_input_files(str(malformed_symptoms))
                assert page.locator("#symptoms .metric").count() == 0
                assert "Aucune télémétrie simulée rapprochée" in page.locator("#phase-focus").inner_text()
            finally:
                malformed_symptoms.unlink(missing_ok=True)
            page.locator("#bundle-file").set_input_files(str(BUNDLE))
            expect(page.locator("#symptoms .metric")).to_have_count(3)
            # A foreign simulator Run must hide the entire one-file walkthrough.
            foreign = json.loads(BUNDLE.read_text(encoding="utf-8"))
            foreign["symptoms"]["sim_run_id"] = "RUN-FFFFFFFFFFFFFFFF"
            invalid_bundle = HERE / "ui_synthetic_invalid_bundle.json"
            invalid_bundle.write_text(json.dumps(foreign), encoding="utf-8")
            try:
                page.locator("#bundle-file").set_input_files(str(invalid_bundle))
                assert page.locator("#content").is_hidden()
                assert page.locator("#symptoms .metric").count() == 0
                expect(page.locator("#error")).to_contain_text("Impossible")
            finally:
                invalid_bundle.unlink(missing_ok=True)
            # A forged AI-qualification flag inside a complete bundle must fail closed.
            forged_bundle = json.loads(BUNDLE.read_text(encoding="utf-8"))
            forged_bundle["receipt"]["presentation"]["diagnostic_ai_qualified"] = True
            invalid_ai_bundle = HERE / "ui_synthetic_forged_ai_bundle.json"
            invalid_ai_bundle.write_text(json.dumps(forged_bundle), encoding="utf-8")
            try:
                page.locator("#bundle-file").set_input_files(str(invalid_ai_bundle))
                expect(page.locator("#content")).to_be_hidden()
                expect(page.locator("#symptoms .metric")).to_have_count(0)
                expect(page.locator("#error")).to_contain_text("Impossible")
                assert page.locator("#fixture-warning").is_hidden()
            finally:
                invalid_ai_bundle.unlink(missing_ok=True)
            # Reload valid data before checking forged AI qualification.
            page.locator("#bundle-file").set_input_files(str(BUNDLE))
            page.locator("#content").wait_for(state="visible")
            # A forged qualification must hide previously verified-looking data.
            bad = json.loads(RECEIPT.read_text(encoding="utf-8"))
            bad["presentation"]["diagnostic_ai_qualified"] = True
            invalid = HERE / "ui_synthetic_invalid_receipt.json"
            invalid.write_text(json.dumps(bad), encoding="utf-8")
            try:
                page.locator("#receipt").set_input_files(str(invalid))
                assert page.locator("#content").is_hidden()
                assert page.locator('#phase-focus').inner_text() == 'Choisir une phase pour expliquer la séquence.'
                assert comparison.inner_text() == ''
                expect(page.locator("#error")).to_contain_text("Impossible")
            finally:
                invalid.unlink(missing_ok=True)
            page.close()
        browser.close()
    print(json.dumps({"result": "CHROMIUM_OFFLINE_UI_PASS",
                      "screenshots": ["catalog-1920x1080.png", "catalog-1600x1000.png", "catalog-1440x900.png",
                                      "ontap-1920x1080.png", "ontap-1600x1000.png", "ontap-1440x900.png"],
                      "catalog_navigation_qualified": True,
                      "synthetic_fixture_only": True,
                      "gamma_integration_qualified": False}))


if __name__ == "__main__":
    main()
