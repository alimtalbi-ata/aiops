"""Existing GAMMA/Playwright journey applied to archived NAS wire Evidence."""
import hashlib
import json
import struct
from pathlib import Path
from playwright.sync_api import expect, sync_playwright
from gamma_browser_evidence import BrowserEvidence
from nas_wire_verify import require


def capture(origin, records, output, source_sha):
    ev=BrowserEvidence(output,source_sha,"GAMMA_NAS_HISTORICAL_WIRE_READBACK")
    ev.manifest.update(historical=True,wire_replayed=False,desktop=[],sources=[])
    with sync_playwright() as pw:
        browser=pw.chromium.launch()
        try:
            page=browser.new_page(viewport={"width":1920,"height":1080},device_scale_factor=1,service_workers="block")
            page.set_default_timeout(20000)
            blocked=[]
            errors=[]
            page.on("pageerror",lambda e: errors.append(str(e)))
            def fence(route):
                req=route.request
                if req.method=="GET" and req.url.startswith(origin+"/"):
                    route.continue_()
                else:
                    blocked.append((req.method,req.url))
                    route.abort()
            page.route("**/*",fence)
            page.goto(origin+"/",wait_until="domcontentloaded")
            page.locator("#overview-persisted-refresh").click()
            expect(page.locator("#overview-persisted-status")).to_contain_text("persisted DEMO runs")
            result=page.locator("#overview-component-result")
            for proof in records:
                rid=proof["run_id"]
                page.locator("#overview-persisted").select_option(rid)
                expect(result).to_be_empty()
                page.locator("#overview-persisted-open").click()
                expect(page.locator("#overview-identity")).to_contain_text(rid)
                path=origin+"/api/v1/component-verification?run_id="+rid
                with page.expect_response(lambda response: response.url==path) as read:
                    page.locator("#overview-component-read").click()
                require(read.value.ok and read.value.json()==proof,"browser readback differs")
                expect(page.locator("#overview-component-state")).to_have_text("Verified historical NAS reads / DENY")
                expect(result).to_contain_text(proof["sim_run_id"])
                expect(result).to_contain_text("5 verified Evidence")
                expect(result).to_contain_text("First: NOT_RECOVERED → Final: RECOVERED")
                expect(result.locator("tbody tr")).to_have_count(4)
                expect(result.locator('td[data-success="true"]')).to_have_count(6)
                expect(result.locator('td[data-success="false"]')).to_have_count(2)
                card=result.get_by_role("region",name="Historical NAS wire evidence")
                require(card.bounding_box()["width"]>=.9*result.bounding_box()["width"],"NAS timeline card too narrow")
                expect(page.locator("#overview-dependency-ai")).to_be_disabled()
                expect(page.locator("#overview-dependency-replay")).to_be_disabled()
                label=proof["profile"]
                ev.capture(page,"nas-"+label+"-panel","#overview-component-panel",run_id=rid,verdict=proof["component_verdict"])
                filename="nas-"+label+"-1920x1080.png"
                page.locator("#overview-component-panel").evaluate(
                    '(el) => { el.scrollIntoView({block:"start"}); window.scrollBy(0,-36); }')
                blob=page.screenshot(animations="disabled",scale="css")
                require(blob[:8]==b"\x89PNG\r\n\x1a\n" and struct.unpack(">II",blob[16:24])==(1920,1080),"invalid desktop capture")
                (Path(output)/filename).write_bytes(blob)
                ev.manifest["desktop"].append({"file":filename,"run_id":rid,"bytes":len(blob),
                    "sha256":hashlib.sha256(blob).hexdigest(),"viewport":[1920,1080]})
                ev.manifest["sources"].append({k:proof[k] for k in ("run_id","sim_run_id","profile","protocol",
                    "incident_id","receipt_sha256","prior_verification","component_verdict","evidence")})
            # A foreign result must not remain visible under the selected Run.
            foreign=dict(records[-1],run_id=records[0]["run_id"])
            def replace(route):
                route.fulfill(status=200,json=foreign)
            page.route(path,replace)
            page.locator("#overview-component-read").click()
            expect(page.locator("#overview-component-state")).to_contain_text("UNKNOWN / DENY")
            expect(result).to_be_empty()
            require(not blocked and not errors,"unexpected browser traffic or errors")
        finally:
            browser.close()
    ev.manifest.update(foreign_run_rejected=True,browser_method="GET_ONLY",worker_submissions=0)
    ev.complete()
    return ev.manifest
