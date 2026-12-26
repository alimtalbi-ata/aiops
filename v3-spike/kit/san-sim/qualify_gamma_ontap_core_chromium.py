"""Chromium interaction test of the optional GAMMA ONTAP panel, with stub readers.

Does not qualify Enterprise authorization or actual Core/E17 transport.
"""
from pathlib import Path
from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
RUN = "RUN-" + "A" * 16
INCIDENT = "INC-CI-INGEST-" + "a" * 32
EVIDENCE = ["EVD-" + x * 16 for x in "ABC"]
CORE_RUN = "RUN-" + "B" * 16
CORE_INCIDENT = "INC-CI-INGEST-" + "b" * 32

observations = [
    dict(phase=p, revision=i + 1, evidence=EVIDENCE[i], active=a, expected=2)
    for i, (p, a) in enumerate(zip(("BASELINE", "DEGRADED", "RESTORED"), (2, 1, 2)))
]
source = dict(schema="gamma.ontap.synthetic-paths.v1", run=RUN,
              incident=INCIDENT, observations=observations,
              timeline=[dict(phase=r["phase"], revision=r["revision"],
                             evidence_id=r["evidence"], source="SYNTHETIC_LAB") for r in observations],
              core_admitted=False, diagnosis_status="NOT_EXECUTED",
              remediation_status="NOT_EXECUTED")
mapping = dict(schema="aiops.demo.ontap-core-publication-map.v1",
               source_e17_run_id=RUN, source_e17_incident_id=INCIDENT,
               source_evidence_ids=EVIDENCE, core_readback_verified=True,
               source_to_core_provenance_verified=False,
               source_evidence_attached_to_core=False, tenant_acl_qualified=False,
               production_authorized=False, diagnosis_executed=False,
               remediation_executed=False, published_core_run_id=CORE_RUN,
               published_core_incident_id=CORE_INCIDENT, published_core_status="CREATED")

with sync_playwright() as playwright:
    browser = playwright.chromium.launch(headless=True)
    for width, height in ((1920, 1080), (1440, 900)):
        page = browser.new_page(viewport={"width": width, "height": height})
        page.set_content('<section id="e17-recovery"><div id="e17-state"></div>'
                         '<input id="e17-original"></section>')
        page.add_script_tag(path=str(HERE / "gamma_observed_e17.js"))
        page.evaluate("""({source, mapping}) => {
            window.readSource = async () => source;
            window.currentMapping = mapping;
            window.readCore = async () => window.currentMapping;
            mountGammaOntap(window.readSource, window.readCore);
        }""", {"source": source, "mapping": mapping})
        page.locator("#e17-original").fill(RUN)
        page.get_by_role("button", name="Lire les observations").click()
        page.get_by_text("Perte de redondance").wait_for()
        assert page.locator("#ontap-e17 .ot-phase").count() == 3
        page.get_by_role("button", name="Vérifier le Run Core").click()
        page.get_by_text(CORE_RUN).wait_for()
        assert "provenance ONTAP" in page.locator(".ot-core-result").inner_text()
        page.locator("#e17-original").fill("RUN-" + "C" * 16)
        assert page.locator(".ot-core").is_hidden()
        assert page.locator(".ot-core-result").inner_text() == ""
        page.locator("#e17-original").fill(RUN)
        page.get_by_role("button", name="Lire les observations").click()
        page.get_by_text("Perte de redondance").wait_for()
        page.evaluate("""() => {
            window.currentMapping = {...window.currentMapping,
              source_e17_incident_id: 'INC-CI-INGEST-' + 'f'.repeat(32)};
        }""")
        page.get_by_role("button", name="Vérifier le Run Core").click()
        page.get_by_text("Correspondance Core indisponible ou non vérifiée.").wait_for()
        assert CORE_RUN not in page.locator(".ot-core-result").inner_text()
        page.evaluate("""mapping => { window.currentMapping = mapping; }""", mapping)
        page.get_by_role("button", name="Vérifier le Run Core").click()
        page.get_by_text(CORE_RUN).wait_for()
        page.evaluate("""() => {
            window.currentMapping = {...window.currentMapping,
              source_evidence_ids: ['EVD-' + 'F'.repeat(16), ...window.currentMapping.source_evidence_ids.slice(1)]};
        }""")
        page.get_by_role("button", name="Vérifier le Run Core").click()
        page.get_by_text("Correspondance Core indisponible ou non vérifiée.").wait_for()
        assert CORE_RUN not in page.locator(".ot-core-result").inner_text()
        page.close()
        print(f"GAMMA_ONTAP_CORE_CHROMIUM_PASS {width}x{height}")
    browser.close()
