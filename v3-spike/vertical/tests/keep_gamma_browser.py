"""Read-only synthetic LAB browser gate; no intercepted responses."""
import json
import re
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

def main(run, out):
    if not re.fullmatch(r"RUN-[A-F0-9]{16}", run):
        raise ValueError("invalid run")
    out.mkdir(parents=True, exist_ok=False)
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width":1920,"height":1080},device_scale_factor=1)
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda err: errors.append(str(err)))
        try:
            page.goto("http://127.0.0.1:18080",wait_until="domcontentloaded")
            with page.expect_response(lambda r: r.url.endswith("/api/v1/incident-catalog")) as pending:
                page.locator("#overview-persisted-refresh").click()
            response = pending.value
            assert response.ok
            catalog = response.json()
            assert catalog["production_authorized"] is False
            assert catalog["operational_decision"] == "DENY"
            assert sum(x["run_id"] == run for x in catalog["items"]) == 1
            page.locator("#overview-persisted").select_option(run)
            page.locator("#overview-persisted-open").click()
            expect(page.locator("#overview-content")).to_be_visible(timeout=30000)
            expect(page.locator("#overview-identity")).to_contain_text(run)
            expect(page.locator("#overview-evidence-count")).to_have_text("3")
            expect(page.locator("#dynamic-hitl-approve")).to_be_disabled()
            providers=page.locator("#keep-provider-catalog")
            expect(providers).to_have_count(1)
            expect(providers.locator("tbody tr")).to_have_count(3)
            for name in ("Prometheus / Alertmanager","Grafana","Zabbix"):
                row=providers.locator("tbody tr").filter(has_text=name)
                expect(row).to_contain_text("Non configuré")
            expect(providers.locator("input,button,form")).to_have_count(0)
            preview=page.locator("#keep-config-preview")
            # Follow the primary operator navigation to the LAB catalogue.
            link=page.locator('header nav[aria-label="Espace opérateur"] a[href="#dynamic-ingestion"]')
            expect(link).to_have_count(1)
            expect(link).to_be_visible()
            link.click()
            expect(page).to_have_url(re.compile(r"#dynamic-ingestion$"))
            expect(page.locator("#dynamic-ingestion")).to_be_visible()
            preview.locator("summary").click()
            expect(preview.locator("form")).to_be_visible()
            requests=[]
            page.on("request",lambda req: requests.append(req.url) if req.method in ("POST","PUT","PATCH","DELETE") else None)
            for provider in ("prometheus","grafana","zabbix"):
                page.locator("#keep-provider").select_option(provider)
                page.locator("#keep-instance").fill(provider+"-01")
                preview.locator("button[type=submit]").click()
                result=json.loads(page.locator("#keep-config-result").inner_text())
                assert result==dict(instance=provider+"-01",provider=provider,enabled=False,state="LOCAL_DRAFT",production_authorized=False)
            page.locator("#keep-instance").fill("invalid instance")
            preview.locator("button[type=submit]").click()
            expect(page.locator("#keep-config-result")).to_have_text("Configuration invalide")
            assert not requests, requests
            assert not errors, errors
            page.screenshot(path=str(out / "keep-gamma-desktop.png"))
            (out / "browser.json").write_text(json.dumps({"run_id":run,"evidence_count":3,"keep_provider_catalog_count":3,"keep_local_preview_count":3,"keep_invalid_rejected":True,"viewport":[1920,1080],"production_authorized":False,"result":"PASS"}))
        except Exception:
            page.screenshot(path=str(out / "keep-gamma-failure.png"),full_page=True)
            raise
        finally:
            browser.close()

if __name__ == "__main__":
    main(sys.argv[1], Path(sys.argv[2]))
