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
origin = {"mattermost":"http://127.0.0.1:18065","glpi":"http://127.0.0.1:18080", "n8n":"http://127.0.0.1:15678"}[app]


def s3_tickets(page):
    from novashop_glpi_campaign import DisposableTicketWriter, publish
    def archive(name, expected):
        content=(Path(__file__).parent/"archives"/name).read_bytes()
        assert hashlib.sha256(content).hexdigest()==expected
        return json.loads(content)
    canonical=archive("twin-readback.json","2eec76452ba7e56a0bf989d003859e4d2a0f4119cef6440deb28384dcb186b6b")
    stored=archive("glpi-readback.json","f3a554720990e5fc29cbc6fd03a47cb3e65c44b24f4084d63e1ea018ac7c0acb")
    with DisposableTicketWriter(18080,os.environ["AIOPS_GLPI_APP_TOKEN"],os.environ["AIOPS_GLPI_USER_TOKEN"]) as client:
        result=publish(client,canonical,allow_create=True)
        assert publish(client,canonical,allow_create=False)==result
        assert result["tickets"]==stored["tickets"]
    page.evaluate("document.fonts.ready")
    for ticket in result["tickets"]:
        tid=ticket["ticket_id"]
        assert tid in (2,3,4)
        page.goto(origin+"/front/ticket.form.php?id="+str(tid))
        page.get_by_text(ticket["binding"]["run"],exact=False).first.wait_for(state="attached")
        page.evaluate("document.fonts.ready")
        page.wait_for_timeout(1400)
        body=page.locator("body").inner_text()
        assert ticket["binding"]["scenario"] in body and ticket["binding"]["evidence"] in body
        assert not page.locator("input[type=password]:visible").count()
        assert page.url.startswith(origin+"/front/ticket.form.php?id="+str(tid))
        print("replay",tid,[x in body for x in ["NOVASHOP_S3_LAB_HISTORICAL","POLICY=DENY",ticket["binding"]["run"],ticket["binding"]["evidence"]]],flush=True)
        page.locator("#gamma-assistant #launch").click()
        print("widget",page.locator("#gamma-assistant #scope").text_content()[:45],flush=True)
        page.locator("#gamma-assistant #propose").click()
        page.locator("#reason").fill("Relecture des sondes uniquement")
        page.screenshot(path=str(root/"approved"/f"hitl-glpi-{tid}.png"),animations="disabled")
        page.locator("#yes" if tid!=3 else "#no").click()
        assert "Production DENY" in page.locator("#gamma-assistant").evaluate("e=>e.shadowRoot.getElementById('feed').innerText")
    (root/"approved"/"readback.json").write_text(json.dumps(result))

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


def mattermost(page):
    import re,runpy
    lab=runpy.run_path("v3-spike/kit/mattermost-native-smoke.py")
    binding=json.loads(Path(os.environ["MM_LAB_BINDING_FILE"]).read_text())
    api=page.request
    header={"Authorization":"Bearer "+binding["auth"]}
    me=api.get(origin+"/api/v4/users/me",headers=header)
    assert me.ok
    uid=me.json()["id"]
    for msg in ["**LAB · NovaShop / S3** — Simulation historique, aucune action en production.",
                "Ticket GLPI #2 · RUN-AA9E10DF0C1BDAC1 · EVD-C22B5DAF901ED1D5",
                "Image, description et vidéo en HTTP 503. Le catalogue répond en HTTP 200.",
                "Revue Analyst et Critic disponible · Cause inconnue · Décision humaine requise pour la simulation."]:
        assert api.post(origin+"/api/v4/posts",headers=header,data={"channel_id":binding["channel_id"],"message":msg}).ok
    prefs=[{"user_id":uid,"category":"tutorial_step","name":uid,"value":"999"},
           {"user_id":uid,"category":"onboarding_task_list","name":"show","value":"false"}]
    assert api.put(origin+"/api/v4/users/me/preferences",headers=header,data=prefs).ok
    page.goto(origin+"/login?openInBrowser=true")
    page.wait_for_timeout(3500)
    for _ in range(4):
        if page.locator("input[type=password]").count():break
        print("landing",urlsplit(page.url).path,page.locator("body").inner_text()[:350],flush=True)
        btn=page.locator("a,button,[role=button]").filter(has_text=re.compile("browser|log in|sign in|web app|continue on web",re.I)).first
        if btn.is_visible():btn.click()
        page.wait_for_timeout(2200)
    if page.locator("input[type=password]").count():
        page.locator("#input_loginId, input[name=loginId], input[autocomplete=username],input[type=text],input[type=email]").first.fill(lab["user"]["email"])
        page.locator("input[type=password]").first.fill(lab["password"])
        page.locator("#saveSetting, button[type=submit]").first.click()
    else:
        page.context.add_cookies([dict(name=k,value=v,url=origin) for k,v in [
            ("MMAUTHTOKEN",binding["auth"]),("MMUSERID",uid)]])
    page.wait_for_timeout(5000)
    print("post-login path",urlsplit(page.url).path,flush=True)
    page.goto(origin+"/aiops-lab/channels/incident-lab?openInBrowser=true")
    page.wait_for_timeout(5000)
    for _ in range(4):
        if "RUN-AA9E10DF0C1BDAC1" in page.locator("body").inner_text():break
        print("LAB path",urlsplit(page.url).path,"controls",page.locator("button,a").all_inner_texts()[:15],flush=True)
        button=page.get_by_text(re.compile("view in browser|open in browser|continue in browser|skip for now|skip tour|skip setup|use in browser|open in web|continue to browser|view in the browser",re.I)).first
        if button.is_visible():button.click()
        else:page.keyboard.press("Escape")
        page.wait_for_timeout(2200)
    if "/incident-lab" not in page.url:
        page.goto(origin+"/aiops-lab/channels/incident-lab?openInBrowser=true")
    page.get_by_text("RUN-AA9E10DF0C1BDAC1",exact=False).first.wait_for(state="attached")
    page.wait_for_timeout(3000)
    for _ in range(3):
        page.keyboard.press("Escape")
        page.wait_for_timeout(400)
    dismiss=page.get_by_text("No thanks",exact=False).first
    if dismiss.is_visible():
        dismiss.click()
        page.wait_for_timeout(1300)
    assert not dismiss.is_visible()
    assert "EVD-C22B5DAF901ED1D5" in page.locator("body").inner_text()
    return "RUN-AA9E10DF0C1BDAC1","incident-lab"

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
    ext=str(Path("v3-spike/vertical/copilot").resolve())
    with pw.chromium.launch_persistent_context(str(root/"bot-profile"),channel="chromium",args=["--disable-extensions-except="+ext,"--load-extension="+ext],viewport={"width":1920,"height":1080},service_workers="block") as browser:
        page=browser.new_page()
        page.set_default_timeout(25000)
        page.route("**/*",lambda route: route.continue_() if route.request.url.startswith(origin+"/") else route.abort())
        try:
            marker, subject = {"mattermost":mattermost,"glpi":glpi,"n8n":n8n}[app](page)
            page.evaluate("document.fonts.ready")
            page.wait_for_timeout(1200)
            assert page.url.startswith(origin+"/")
            assert not page.locator("input[type=password]:visible").count()
            assert marker in page.locator("body").inner_text()
            assert not page.locator('[role="dialog"]:visible').count()
            raw=page.screenshot(animations="disabled",style="#gamma-assistant{visibility:hidden!important}")
            out=root/"approved"
            (out/(app+".png")).write_bytes(raw)
            (out/"receipt.json").write_text(json.dumps(dict(app=app,marker=marker,subject=subject,
                sha=os.environ["GITHUB_SHA"],sha256=hashlib.sha256(raw).hexdigest(),
                synthetic=True,production_authorized=False)))
            if app=="glpi": s3_tickets(page)
            if app=="mattermost":
                page.locator("#launch").click()
                page.locator("#propose").click()
                page.locator("#reason").fill("Vérifier le stockage sans modifier le ticket")
                page.screenshot(path=str(out/"hitl-mattermost.png"),animations="disabled")
        except Exception:
            print("page", urlsplit(page.url).path[:20], "dialogs",
                  page.locator('[role="dialog"]:visible').count(),flush=True)
            raise
