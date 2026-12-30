"""Capture only synthetic, isolated CI screens, never a deployed service."""
import hashlib
import json
import os
import secrets
import sys
from pathlib import Path
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright

root = Path(os.environ["RUNNER_TEMP"])
app = sys.argv[1]
if (os.environ["RUNNER_ENVIRONMENT"] != "github-hosted"
        or os.environ["GITHUB_REF"] != "refs/heads/lab/gamma-native-shots-068034b3"):
    raise RuntimeError("isolated branch required")
origin = {"glpi":"http://127.0.0.1:18080", "n8n":"http://127.0.0.1:15678"}[app]


def glpi(page):
    tid = json.loads((root / "glpi-fixture.json").read_text())["ticket_id"]
    assert type(tid) is int and tid > 0
    page.goto(origin + "/")
    page.locator("input[name=login_name],input[autocomplete=username],#login_name").first.fill("glpi")
    page.locator("input[type=password]").first.fill("glpi")
    page.locator("button[type=submit],input[type=submit]").first.click()
    page.wait_for_load_state("domcontentloaded")
    page.goto(origin + "/front/ticket.form.php?id=" + str(tid))
    page.get_by_text("AIOPS-V3-CI-TICKET", exact=False).first.wait_for(state="attached")
    assert str(tid) == page.url.split("id=")[-1].split("&")[0]
    return "AIOPS-V3-CI-TICKET", str(tid)


def n8n(page):
    api = page.request
    owner = api.post(origin + "/rest/owner/setup",data={
        "email":"demo@example.invalid","firstName":"Demo","lastName":"LAB",
        "password":secrets.token_hex(16)+"Z9!"})
    print("owner",owner.status,flush=True)
    assert owner.ok
    flow = json.loads(Path("integration/n8n/v3/novashop-reference.json").read_text())
    assert flow["active"] is False and len(flow["nodes"]) == 2
    response = api.post(origin + "/rest/workflows", data=flow)
    print("workflow",response.status,flush=True)
    assert response.ok
    saved = response.json()["data"]
    assert not saved.get("active") and saved["id"].isalnum()
    page.goto(origin + "/workflow/" + saved["id"])
    page.get_by_text("Manual LAB trigger",exact=False).first.wait_for(state="visible")
    page.keyboard.press("Escape")
    assert "Read existing NovaShop Run and GLPI binding" in page.locator("body").inner_text()
    return "Manual LAB trigger", flow["name"]


with sync_playwright() as pw:
    with pw.chromium.launch() as browser:
        page=browser.new_page(viewport={"width":1920,"height":1080},service_workers="block")
        page.set_default_timeout(25000)
        page.route("**/*",lambda route: route.continue_() if route.request.url.startswith(origin+"/") else route.abort())
        try:
            marker, subject = {"glpi":glpi,"n8n":n8n}[app](page)
            page.evaluate("document.fonts.ready")
            page.wait_for_timeout(1200)
            assert page.url.startswith(origin+"/")
            assert not page.locator("input[type=password]:visible").count()
            assert marker in page.locator("body").inner_text()
            assert not page.locator('[role="dialog"]:visible').count()
            raw=page.screenshot(animations="disabled")
            out=root/"approved"
            (out/(app+".png")).write_bytes(raw)
            (out/"receipt.json").write_text(json.dumps(dict(app=app,marker=marker,subject=subject,
                sha=os.environ["GITHUB_SHA"],sha256=hashlib.sha256(raw).hexdigest(),
                synthetic=True,production_authorized=False)))
        except Exception:
            print("page", urlsplit(page.url).path.split("/")[1][:24], "dialogs",
                  page.locator('[role="dialog"]:visible').count(),flush=True)
            raise
