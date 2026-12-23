"""Real Chromium operator readback; no mocked successful receipt or action."""
import json
import os
from pathlib import Path
import re
import sys
from playwright.sync_api import sync_playwright,expect
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'vertical'))
from gamma_browser_evidence import BrowserEvidence

origin,root=sys.argv[1:3]
assert sys.argv[3:] in ([],["not-recovered"])
negative=sys.argv[3:]==["not-recovered"]
name="temporal-e17-not-recovered" if negative else "temporal-e17"
status="NOT_RECOVERED" if negative else "RECOVERED"
assert re.fullmatch(r"http://127\.0\.0\.1:[0-9]{4,5}",origin)
assert int(origin.rsplit(":",1)[1]) not in (7770,7777,7790)
root=Path(root)
assert root==Path("/tmp/aiops-v3-rootless-ci")
assert os.environ.get("GITHUB_ACTIONS")=="true" and os.getuid()!=0
captures=BrowserEvidence(root/"chromium-e17"/status.lower().replace("_","-"),os.environ["GITHUB_SHA"],"REAL_WORKER_PERSISTED_READBACK")
report=json.loads((root/(name+".json")).read_text())
proof=json.loads((root/(name+"-gamma.json")).read_text())
assert report["verification"]["status"]==proof["verification"]==status
if negative:
    assert report["test_scenario"]=="POST_ACTION_INDEPENDENT_LAB_DELAY"
    assert report["verification"]["measurements"]["within_baseline_tolerance"] is False
rid=report["workflow_id"]
comparison=report["verification"]["comparison_run_id"]
receipt=report["action_receipt"]["receipt_id"]
digest=report["action_receipt_sha256"]
assert proof["action_receipt_sha256"]==digest
assert all(re.fullmatch(r"RUN-[A-F0-9]{16}",x) for x in (rid,comparison))
with sync_playwright() as pw:
    browser=pw.chromium.launch(headless=True)
    page=browser.new_page(viewport={"width":1440,"height":900})
    page.set_default_timeout(75000)
    page.set_default_navigation_timeout(75000)
    errors=[]
    requests=[]
    page.on("request",lambda req: requests.append((req.method,req.url)) if req.url.startswith(origin+"/api/") else None)
    page.on("pageerror",lambda e: errors.append(str(e)))
    page.goto(origin,wait_until="domcontentloaded")
    def select(a,b):
        page.locator("#e17-original").fill(a)
        page.locator("#e17-comparison").fill(b)
    def verified():
        expect(page.locator("#e17-state")).to_have_text(status+" — server-verified synthetic lab measurements / DENY",timeout=75000)
        expect(page.locator("#e17-measures")).to_be_visible()
        expect(page.locator("#e17-chart")).to_be_visible()
        for field,key in (("baseline","baseline_ms"),("incident","incident_ms"),("after","recovery_ms")):
            expect(page.locator("#e17-"+field)).to_have_text(f"{report['verification']['measurements'][key]:.3f} ms")
        for value in (rid,comparison,receipt,digest):
            expect(page.locator("#e17-proof")).to_contain_text(value)
    def cleared():
        expect(page.locator("#e17-state")).to_contain_text("UNKNOWN / DENY")
        expect(page.locator("#e17-measures")).to_be_hidden()
        expect(page.locator("#e17-chart")).to_be_hidden()
        expect(page.locator("#e17-proof")).to_be_empty()
        expect(page.locator(".gamma-verify-proof")).to_be_hidden()
        expect(page.locator(".gamma-verify-deltas dd")).to_have_count(0)
    # Both real verdicts must be available through the business catalogue.
    page.locator("#overview-persisted-refresh").click()
    expect(page.locator("#overview-persisted-status")).to_contain_text("persisted DEMO runs")
    captures.capture(page,"01-catalogue","#operator-overview")
    page.locator("#overview-persisted").select_option(rid)
    page.locator("#overview-persisted-open").click()
    expect(page.locator("#overview-content")).to_be_visible(timeout=75000)
    expect(page.locator("#overview-identity")).to_contain_text(rid)
    expect(page.locator("#overview-identity")).to_contain_text(report["action_receipt"]["binding"]["incident_id"])
    for ref in report["verification"]["original_evidence"]:
        expect(page.locator("#overview-evidence")).to_contain_text(ref["evidence_id"]+" · "+ref["payload_hash"])
    # Exercise the actual operator links: no DOM bypass of either disclosure.
    drawer=page.locator(".gamma-evidence-drawer")
    menu=page.locator("header details")
    expect(drawer).not_to_have_attribute("open","")
    expect(menu).not_to_have_attribute("open","")
    page.locator(".gamma-case-evidence-link").click()
    expect(drawer).to_have_attribute("open","")
    expect(page.locator("#overview-evidence")).to_be_visible()
    captures.capture(page,"02-context","#overview-content",run_id=rid)
    expect(menu).not_to_have_attribute("open","")
    expect(page.locator("#e17-recovery")).to_be_hidden()
    page.locator("#overview-verify-open").click()
    expect(menu).to_have_attribute("open","")
    expect(page.locator("#e17-recovery")).to_be_focused()
    expect(page.locator("#e17-catalog-read")).to_be_visible()
    expect(page.locator("#e17-original")).to_have_value(rid)
    page.locator("#e17-catalog-read").click()
    expect(page.locator("#e17-catalog-state")).to_contain_text("distinct candidates")
    assert rid not in page.locator("#e17-catalog-choice option").evaluate_all("(options)=>options.map(o=>o.value)")
    page.locator("#e17-catalog-choice").select_option(comparison)
    expect(page.locator("#e17-comparison")).to_have_value(comparison)
    cleared()
    assert not any("/api/v1/e17/recovery?" in url for _,url in requests), "implicit Verify"
    with page.expect_response(lambda r:"/api/v1/e17/recovery?" in r.url) as reply:
        page.locator("#e17-read").click()
    response=reply.value
    assert response.status==200
    assert response.json()["worker"]["action_receipt_sha256"]==digest
    assert "authorization" not in response.request.headers
    verified()
    proof_drawer=page.locator(".gamma-verify-proof")
    expect(proof_drawer).to_be_visible()
    expect(proof_drawer).not_to_have_attribute("open","")
    proof_drawer.locator("summary").click()
    expect(page.locator("#e17-proof")).to_be_visible()
    for value in (rid,comparison,receipt,digest):
        expect(page.locator("#e17-proof")).to_contain_text(value)
    proof_drawer.locator("summary").click()
    expect(page.locator("#e17-proof")).to_be_hidden()
    chart=page.locator("#e17-chart").bounding_box()
    operation=page.locator("#e17-operation-summary").bounding_box()
    assert chart and operation and abs(chart["y"]-operation["y"])<=2 and operation["x"]>chart["x"], "Verify panels not aligned"
    captures.capture(page,"03-verify","#e17-recovery",run_id=rid,verdict=status)
    # Selection change instantly clears the displayed proof; wrong run fails closed.
    select(comparison,rid)
    cleared()
    page.locator("#e17-read").click()
    expect(page.locator("#e17-state")).to_have_text("UNKNOWN / DENY — recovery not verified",timeout=75000)
    cleared()
    captures.capture(page,"04-mismatched-run-denied","#e17-recovery",run_id=rid,verdict="UNKNOWN")
    select(rid,comparison)
    # Delay the actual successful response without altering or fabricating it.
    def stale(route):
        real=route.fetch(timeout=75000)
        assert real.status==200 and real.json()["worker"]["action_receipt_sha256"]==digest
        page.locator("#e17-comparison").fill(rid)
        route.fulfill(response=real)
    page.route("**/api/v1/e17/recovery?*",stale,times=1)
    with page.expect_response(lambda r:"/api/v1/e17/recovery?" in r.url):
        page.locator("#e17-read").click()
    page.wait_for_timeout(250)
    cleared()
    select(rid,comparison)
    page.locator("#e17-read").click()
    verified()
    page.locator("#clear").click()
    cleared()
    assert not errors,errors
    assert all(method=="GET" for method,_ in requests), "readback issued non-GET API request"
    captures.complete()
    browser.close()
print(json.dumps({"classification":"V3_GAMMA_E17_OPERATOR_BROWSER","result":"PASS",
                  "original_run_id":rid,"comparison_run_id":comparison,
                  "action_receipt_sha256":digest,"verification":status,
                  "stale_response_rejected":True,"catalogue_selection_without_typed_ids":True,
                  "operator_evidence_and_verify_navigation":True,
                  "read_only_http":True,"production_authorized":False},sort_keys=True))
