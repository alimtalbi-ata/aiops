"""Read-only Chromium smoke and desktop captures for the GAMMA UI refonte.

This test does not claim that backend, E17 or signed OCI are qualified.
"""
from pathlib import Path
import os
from playwright.sync_api import sync_playwright, expect

source = Path(__file__).resolve().parents[1] / "vertical" / "operator.html"
out = Path(os.environ.get("GAMMA_CAPTURE_DIR", "/tmp/gamma-ui-refonte"))
out.mkdir(parents=True, exist_ok=True)
assert source.is_file()
with sync_playwright() as pw:
    browser = pw.chromium.launch(headless=True)
    for width, height in ((1920, 1080), (1600, 1000), (1440, 900)):
        page = browser.new_page(viewport={"width": width, "height": height}, device_scale_factor=1)
        page.goto(source.as_uri(), wait_until="domcontentloaded")
        expect(page.locator(".gamma-noc-hero")).to_be_visible()
        expect(page.locator("#operator-overview")).to_be_visible()
        expect(page.locator("#overview-content")).to_be_hidden()
        expect(page.locator("#overview-persisted-status")).to_contain_text("UNKNOWN / DENY")
        expect(page.locator("#overview-persisted-open")).to_be_disabled()
        assert page.locator("#overview-evidence").count() == 1
        assert page.locator("#e17-state").count() == 1
        assert page.locator("#timeline-signals").count() == 1
        assert page.get_by_text("Evidence identifiers and SHA-256", exact=True).count() == 1
        assert page.locator("body").evaluate("(el) => el.scrollWidth <= window.innerWidth + 2"), "Horizontal page overflow"
        page.screenshot(path=str(out / f"gamma-noc-{width}x{height}.png"), full_page=True)
        # A clearly marked presentation fixture exercises bounded catalogue
        # counts, filters, state colours and layout without calling the backend.
        expect(page.locator(".gamma-queue-kpi strong").first).to_have_text("—")
        page.evaluate("""() => {
            const rows = [
                ["P1","BLOCKED"],["P1","RUNNING"],["P2","WAITING"],
                ["P3","CREATED"],["P4","RESOLVED"],["UNKNOWN","FAILED"],
                ["P3","CANCELLED"],["P3","RUNNING"]
            ].map(([severity,status],i)=>({
                run_id:"RUN-"+String(i+1).padStart(16,"0"),
                incident_id:"INC-CI-INGEST-"+String(i+1).padStart(32,"0"),
                mode:"DEMO",status,severity,created_at:"2026-01-01T10:0"+i+":00Z"
            }));
            const data=validatedOverviewCatalogue({
                classification:"SYNTHETIC_GAMMA_INCIDENT_CATALOG",items:rows,
                bounded:true,limit:50,truncated:false,production_authorized:false,
                tenant_acl_qualified:false,operational_decision:"DENY"
            });
            for(const [key,value] of data)persistedOverviewRuns.set(key,value);
            queueLoaded=true;refreshDesktopCatalogue();
            document.getElementById("overview-persisted-status").textContent=
                "FIXTURE VISUELLE · 8 Runs fictifs · aucun backend ni incident attesté / DENY";
        }""")
        queue = page.locator("#queue-view")
        expect(queue.locator(".gamma-queue-kpi strong")).to_have_text(["8","3","2","1"])
        expect(queue.locator("tbody tr")).to_have_count(8)
        p1 = queue.locator('[data-filter-field="severity"][data-filter-value="P1"]')
        p1.click()
        expect(p1).to_have_attribute("aria-pressed","true")
        expect(p1).to_be_focused()
        expect(queue.locator("tbody tr")).to_have_count(2)
        expect(queue.locator(".gamma-queue-kpi strong")).to_have_text(["8","3","2","1"])
        p1.click()
        expect(queue.locator("tbody tr")).to_have_count(8)
        blocked = queue.locator('[data-filter-field="status"][data-filter-value="BLOCKED"]')
        blocked.click()
        expect(queue.locator("tbody tr")).to_have_count(1)
        expect(queue.locator("tbody tr")).to_contain_text("BLOCKED")
        blocked.click()
        expect(queue.locator("tbody tr")).to_have_count(8)
        assert page.locator("body").evaluate("(el) => el.scrollWidth <= window.innerWidth + 2"), "Horizontal page overflow with populated dashboard"
        page.locator("#operator-overview").evaluate("(el) => el.scrollIntoView({block:'start'})")
        first_row = queue.locator("tbody tr").first.bounding_box()
        assert first_row is not None, "Populated catalogue row has no layout"
        assert first_row["y"] >= 0 and first_row["y"] + first_row["height"] <= height, (
            f"First incident row must be visible at {width}x{height}: {first_row}"
        )
        expect(page.locator("#operator-overview > .gamma-safety")).to_be_visible()
        page.screenshot(path=str(out / f"gamma-noc-catalogue-fixture-{width}x{height}.png"), full_page=False)
        page.evaluate("clearPersistedOverview()")
        expect(queue.locator(".gamma-queue-kpi strong").first).to_have_text("—")
        expect(p1).to_be_disabled()
        # Presentation-only fixture: expose the selected-case workspace without
        # creating a backend Run, evidence, approval or recovery receipt.
        page.evaluate("""() => {
            document.getElementById("overview-identity").textContent = "RUN-0000000000000000";
            document.getElementById("overview-core-status").textContent = "CREATED";
            document.getElementById("overview-evidence-count").textContent = "0";
            document.getElementById("overview-content").hidden = false;
        }""")
        expect(page.locator("#noc-selected-run")).to_have_text("RUN-0000000000000000")
        expect(page.locator("#noc-selected-state")).to_have_text("CREATED")
        expect(page.locator("#noc-selected-evidence")).to_have_text("0")
        evidence_drawer = page.locator(".gamma-evidence-drawer")
        expect(evidence_drawer).to_be_visible()
        expect(evidence_drawer).not_to_have_attribute("open", "")
        page.locator(".gamma-case-evidence-link").click()
        expect(evidence_drawer).to_have_attribute("open", "")
        menu = page.locator("header details")
        for button, target in (
            ("#overview-timeline-open", "#enterprise-workbench"),
            ("#overview-verify-open", "#e17-recovery"),
            ("#overview-hitl-open", "#dynamic-ingestion"),
        ):
            if button == "#overview-hitl-open":
                page.locator(".gamma-journey [data-ux='2']").click()
            expect(page.locator(target)).to_be_hidden()
            page.locator(button).click()
            expect(menu).to_have_attribute("open", "")
            expect(page.locator(target)).to_be_visible()
            menu.locator("summary").click()
            expect(page.locator(target)).to_be_hidden()
        # The presentation fixture has not set the real selectedDynamicRun.
        expect(page.locator("#e17-original")).to_have_value("")
        expect(page.locator("#e17-state")).to_contain_text("UNKNOWN / DENY")
        page.evaluate("""() => {
            document.getElementById("overview-content").hidden = true;
        }""")
        expect(page.locator("#noc-selected-run")).to_have_text("À sélectionner")
        expect(page.locator("#noc-selected-evidence")).to_have_text("—")
        page.close()
    browser.close()
print(f"PASS static Chromium GAMMA UI smoke, scoped catalogue, navigation and screenshots: {out}")

