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


def activate(button):
    button.wait_for(state="visible")
    button.evaluate("""b=>{b.addEventListener('click',e=>b.dataset.clicked=String(e.isTrusted),{once:true})}""")
    button.click(delay=90)
    assert button.get_attribute("data-clicked")=="true",button.page.evaluate("window.inputLog.slice(-8)")
    button.evaluate("b=>delete b.dataset.clicked")

def launch(p):
    activate(p.locator("#gamma-assistant #launch"))
    p.locator("#gamma-assistant #panel").wait_for(state="visible",timeout=6000)

def projection(name):
    widget=Path("v3-spike/vertical/copilot/copilot.js").read_text()
    line,=[v for v in widget.splitlines() if v.startswith(" const "+name+"=")]
    return json.loads(line.split("=",1)[1][:-1])

def channel_name(tid):
    return {2:"incident-lab",3:"incident-lab-3",4:"incident-lab-4"}[tid]

def relay(page,tid):
    info=projection("cases")[str(tid)]
    reason={2:"Vérifier les sondes S3",3:"Version de référence non confirmée",4:"Contrôler le seuil de 500 ms"}[tid]
    expected="Proposition refusée" if tid==3 else "Simulation validée"
    def control(p, name):
        return p.locator("#gamma-assistant #"+name)
    def state(p, text):
        control(p,"status").filter(has_text=text).wait_for(state="visible")
    def capture(p, name):
        p.screenshot(path=str(root/"approved"/(name+f"-{tid}.png")),animations="disabled")
    def posts():
        binding=json.loads(Path(os.environ["MM_LAB_BINDING_FILE"]).read_text())
        response=page.request.get("http://127.0.0.1:18065/api/v4/channels/"+channel_id+"/posts",
                                  headers={"Authorization":"Bearer "+binding["auth"]})
        assert response.ok
        saved=response.json()["posts"]
        for post in saved.values():
            assert post["channel_id"]==channel_id
            assert reason not in post["message"] and "Brouillon privé" not in post["message"]
        return {key:hashlib.sha256(p["message"].encode()).hexdigest() for key,p in saved.items()}
    state(page,"En attente")
    control(page,"reason").fill("Brouillon privé GLPI")
    capture(page,"01-glpi")
    chat=page.context.new_page()
    chat.route("**/*",lambda route:route.continue_() if route.request.url.startswith("http://127.0.0.1:18065/") else route.abort())
    channel_id=mattermost(chat,tid)
    initial=posts()
    thread=projection("thread") if tid==2 else projection("extraThreads")[str(tid)]
    expected_posts=[hashlib.sha256(f"**LAB simulé · {role}** — {summary}\n{why}".encode()).hexdigest()
                    for role,summary,why in thread]
    assert len(thread)==5 and all(list(initial.values()).count(h)==1 for h in expected_posts)
    assert info["run"] in chat.locator("body").inner_text()
    capture(chat,"canal")
    launch(chat)
    state(chat,"En attente · GLPI")
    activate(control(chat,"propose"))
    assert control(chat,"reason").input_value()==""
    control(chat,"reason").fill(reason)
    # Remain on both applications across multiple worker polling intervals.
    chat.wait_for_timeout(2800)
    assert control(page,"reason").input_value()=="Brouillon privé GLPI"
    assert control(chat,"reason").input_value()==reason
    for tab in (page,chat):
        assert control(tab,"review").is_visible()
        assert control(tab,"yes").is_enabled() and control(tab,"no").is_enabled()
    capture(chat,"02-mattermost")
    activate(control(chat,"no" if tid==3 else "yes"))
    state(chat,"Décision enregistrée")
    assert reason in control(chat,"feed").inner_text()
    activate(control(chat,"audit-chat"))
    assert f"Ticket GLPI #{tid}" in control(chat,"audit-detail").inner_text()
    activate(control(chat,"audit-next"))
    assert {2:"503",3:"404",4:"811"}[tid] in control(chat,"audit-detail").inner_text()
    capture(chat,"audit-mattermost")
    control(chat,"audit-list").locator("button").last.click()
    assert expected in control(chat,"audit-detail").inner_text()
    assert reason not in control(chat,"audit-detail").inner_text()
    activate(control(chat,"audit-close"))
    chat.reload(wait_until="domcontentloaded")
    chat.wait_for_function("args=>args.every(x=>document.body.innerText.includes(x))",arg=[info["run"],info["evidence"]])
    chat.wait_for_timeout(1800)
    assert urlsplit(chat.url).path.endswith("/"+channel_name(tid))
    assert not chat.locator("input[type=password]:visible").count()
    launch(chat)
    state(chat,"Décision enregistrée")
    reloaded=control(chat,"feed").inner_text()
    assert expected in reloaded and "Décision dans Mattermost" in reloaded
    assert reason not in reloaded and "Brouillon privé" not in reloaded
    assert control(chat,"propose").is_hidden() and control(chat,"reason").input_value()==""
    capture(chat,"mattermost-relecture")
    chat.close()
    state(page,"Décision enregistrée")
    text=control(page,"feed").inner_text()
    assert "Décision dans Mattermost" in text and expected in text
    assert reason not in text and "Brouillon privé" not in text
    assert control(page,"reason").input_value()=="" and control(page,"review").is_hidden()
    capture(page,"03-glpi-retour")
    page.reload()
    page.wait_for_function("args=>args.every(x=>document.body.innerText.includes(x))",arg=[info["run"],info["evidence"],"POLICY=DENY","NOVASHOP_S3_LAB_HISTORICAL"])
    page.evaluate("document.fonts.ready")
    page.wait_for_timeout(1400)
    launch(page)
    state(page,"Décision enregistrée")
    assert control(page,"propose").is_hidden()
    assert posts()==initial
    print("GAMMA_NATIVE_151_POLL_AND_RELOAD_PASS",tid,flush=True)
    result=dict(ticket=tid,run=info["run"],evidence=info["evidence"],channel=channel_name(tid),
                decision=expected,source="Mattermost",private_reason_transferred=False,
                posts_unchanged=True,fixture_messages=len(thread),message_sha256=expected_posts,
                version="1.5.1",drafts_preserved=True,mattermost_reload=True,glpi_reload=True,
                candidate="f9aa91ce1be40302f378beef234f95a6ca443260",production_authorized=False,synthetic=True)
    (root/"approved"/f"relay-{tid}.json").write_text(json.dumps(result,ensure_ascii=False,indent=2))
    print("GAMMA_NATIVE_RELAY_PASS",tid,flush=True)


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
    tickets={row["ticket_id"]:row for row in result["tickets"]}
    # Keep one review tab for all six visits. The login tab drops input in this fixture.
    page=page.context.new_page()
    page.route("**/*",lambda route:route.continue_() if route.request.url.startswith(origin+"/") else route.abort())
    original=page
    for index,tid in enumerate((2,3,4,3,2,4)):
        ticket=tickets[tid]
        assert page is original
        page.goto(origin+"/front/ticket.form.php?id="+str(tid))
        page.get_by_text(ticket["binding"]["run"],exact=False).first.wait_for(state="attached")
        page.evaluate("document.fonts.ready")
        page.wait_for_timeout(1400)
        body=page.locator("body").inner_text()
        assert ticket["binding"]["scenario"] in body and ticket["binding"]["evidence"] in body
        assert not page.locator("input[type=password]:visible").count()
        assert page.url.startswith(origin+"/front/ticket.form.php?id="+str(tid))
        print("replay",tid,[x in body for x in ["NOVASHOP_S3_LAB_HISTORICAL","POLICY=DENY",ticket["binding"]["run"],ticket["binding"]["evidence"]]],flush=True)

        launch(page)
        page.locator("#gamma-assistant #panel").wait_for(state="visible")
        print("widget",page.locator("#gamma-assistant #scope").text_content()[:45],flush=True)
        status=page.locator("#gamma-assistant #status")
        feed=page.locator("#gamma-assistant #feed")
        assert "GLPI nº "+str(tid) in page.locator("#gamma-assistant #scope").inner_text()
        assert page.locator("#gamma-assistant #reason").input_value()==""
        if index>=3:
            status.filter(has_text="Décision enregistrée").wait_for()
            text=feed.inner_text()
            assert ticket["binding"]["run"] in text
            assert not any(t["binding"]["run"] in text for k,t in tickets.items() if k!=tid)
            assert ("Proposition refusée" if tid==3 else "Simulation validée") in text
            assert "Décision dans Mattermost" in text
            assert "Motif" not in text and "Brouillon privé" not in text
            assert page.locator("#gamma-assistant #propose").is_hidden()
            page.screenshot(path=str(root/"approved"/f"decision-{tid}.png"),animations="disabled")
            continue
        status.filter(has_text="À examiner").wait_for()
        activate(page.locator("#gamma-assistant #propose"))
        relay(page,tid)
    with DisposableTicketWriter(18080,os.environ["AIOPS_GLPI_APP_TOKEN"],os.environ["AIOPS_GLPI_USER_TOKEN"]) as client:
        assert publish(client,canonical,allow_create=False)==result
    print("GAMMA_TRUSTED_SAME_TAB_PASS 2 3 4 3 2 4",flush=True)
    print("GLPI_INVENTORY_UNCHANGED_PASS",flush=True)
    (root/"approved"/"readback.json").write_text(json.dumps(result))

    # Separate private notes for the disposable UI only, after validating unchanged historical fixtures.
    from urllib.request import Request
    cases=json.loads(Path("v3-spike/vertical/copilot/incidents.json").read_text())
    with DisposableTicketWriter(18080,os.environ["AIOPS_GLPI_APP_TOKEN"],os.environ["AIOPS_GLPI_USER_TOKEN"]) as client:
        for tid in (2,3,4):
            info=cases[str(tid)]
            original,trail=client.read_ticket(tid)
            assert not trail and original["name"]=="[SYNTHETIC] "+info["run"]
            assert info["evidence"] in original["content"]
            rows=" · ".join(f"{key} HTTP {code} ({ms} ms)" for key,code,ms in info["during"])
            after=" · ".join(f"{key} HTTP {code} ({ms} ms)" for key,code,ms in info["after"])
            review=projection("reviews")[str(tid)]
            entries=[
                "01 Réception LAB — "+info["name"]+" | "+info["when"]+" | "+info["alert"]+" "+info["scope"],
                "02 Investigation — python incident_cli.py "+str(tid)+" during | "+rows+" | CI 49044515561",
                "03 Analyse de cause — "+info["hypothesis"]+" Analyst SELECT_CANDIDATE C001 — "+info["alert"]+" "+info["scope"]+" Critic AGREE_CANDIDATE — même preuve "+info["evidence"]+" sans confirmation indépendante. RCA inconnue. DENY. Lecture guidée de "+review["review_id"],
                "04 Demande humaine HITL — "+info["question"]+" Réponse attendue. Aucune approbation réelle.",
                "05 Proposition — "+info["plan"]+" "+info["fallback"],
                "06 Exécution et santé — Aucune exécution par GAMMA. Mesures historiques de l’opérateur LAB | "+after,
                "07 Rapport LAB — "+info["criteria"]+". Contrôle historique uniquement. Ticket ouvert, décision humaine nécessaire. Production DENY."
            ]
            ids=[]
            for note in entries:
                body=json.dumps({"input":{"itemtype":"Ticket","items_id":tid,"content":note,"is_private":1}}).encode()
                req=Request(client.base+"ITILFollowup",data=body,headers={"App-Token":client.app_token,"Session-Token":client.session,"Content-Type":"application/json"},method="POST")
                with client.opener.open(req,timeout=10) as response:
                    ids.append(json.load(response)["id"])
            current,trail=client.read_ticket(tid)
            assert {r["id"] for r in trail}==set(ids) and len(ids)==7
            assert all(int(r["is_private"])==1 and int(r["items_id"])==tid for r in trail)
            assert current["name"]==original["name"] and current["content"]==original["content"]
            page.goto(origin+"/front/ticket.form.php?id="+str(tid))
            page.get_by_text("07 Rapport LAB",exact=False).first.wait_for(state="attached")
            page.evaluate("document.fonts.ready")
            page.wait_for_timeout(1200)
            assert not page.locator("input[type=password]:visible").count()
            assert info["run"] in page.locator("body").inner_text()
            page.screenshot(path=str(root/"approved"/f"journal-{tid}.png"),style="#gamma-assistant{visibility:hidden!important}")
            print("GAMMA_PRIVATE_FOLLOWUPS_PASS",tid,len(trail),current["status"],flush=True)

            def control(name):
                return page.locator("#gamma-assistant #"+name)
            def tap(name):
                control(name).click(timeout=7000)
            tap("flow-open")
            assert str(tid) in control("case-name").inner_text()
            for name in ("take","investigate","collect","attach","qualify","send-request"):
                tap(name)
            control("reply-by").fill("Astreinte LAB")
            control("reply").fill("Exercice isolé, contrôle des données archivées.")
            tap("respond")
            tap("submit-plan")
            control("judge").fill("Responsable de test")
            control("why").fill("Démonstration sans action réelle")
            if tid==3:
                tap("deny-plan")
                assert "Refus" in control("case-report").inner_text()
            else:
                tap("accept-plan")
                tap("simulate")
                tap("verify-health")
                assert "PASS" in control("health-result").inner_text()
                tap("finish")
            assert info["evidence"] in control("case-report").inner_text()
            report=control("case-report").text_content()
            assert "Astreinte LAB" in report and "Responsable de test" in report
            assert ("Exécution · Non effectuée" if tid==3 else "Contrôle de santé historique · PASS") in report
            assert "Production DENY" in report and "RCA UNKNOWN" in report
            (root/"approved"/f"GLPI-{tid}-rapport.txt").write_text(report)
            tap("case-close")
            final,notes=client.read_ticket(tid)
            assert final["status"]==current["status"] and {r["id"] for r in notes}==set(ids)
            print("GAMMA_NATIVE_CASEBOOK_PASS",tid,flush=True)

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


def mattermost(page,tid=2):
    origin="http://127.0.0.1:18065"
    import re,runpy
    if tid==2:
        lab=runpy.run_path("v3-spike/kit/mattermost-native-smoke.py")
    info=projection("cases")[str(tid)]
    binding=json.loads(Path(os.environ["MM_LAB_BINDING_FILE"]).read_text())
    api=pw.request.new_context()
    header={"Authorization":"Bearer "+binding["auth"]}
    me=api.get(origin+"/api/v4/users/me",headers=header)
    assert me.ok
    uid=me.json()["id"]
    channel_id=binding["channel_id"]
    if tid!=2:
        created=api.post(origin+"/api/v4/channels",headers=header,data={"team_id":binding["team_id"],
            "name":channel_name(tid),"display_name":f"Incident LAB {tid}","type":"O"})
        assert created.ok and created.json()["name"]==channel_name(tid), ("create LAB channel",tid,created.status)
        channel_id=created.json()["id"]
    thread=projection("thread") if tid==2 else projection("extraThreads")[str(tid)]
    for role,summary,why in thread:
        msg=f"**LAB simulé · {role}** — {summary}\n{why}"
        post=api.post(origin+"/api/v4/posts",headers=header,data={"channel_id":channel_id,"message":msg})
        assert post.ok, ("post LAB fixture",tid,post.status)
        saved=api.get(origin+"/api/v4/posts/"+post.json()["id"],headers=header)
        assert saved.ok and saved.json()["message"]==msg and saved.json()["channel_id"]==channel_id
    print("GAMMA_MM_READBACK_PASS",len(thread),flush=True)
    if tid==2:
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
    api.dispose()
    print("post-login path",urlsplit(page.url).path,flush=True)
    page.goto(origin+"/aiops-lab/channels/"+channel_name(tid)+"?openInBrowser=true")
    page.wait_for_timeout(5000)
    for _ in range(4):
        if info["run"] in page.locator("body").inner_text():break
        print("LAB path",urlsplit(page.url).path,"controls",page.locator("button,a").all_inner_texts()[:15],flush=True)
        button=page.get_by_text(re.compile("view in browser|open in browser|continue in browser|skip for now|skip tour|skip setup|use in browser|open in web|continue to browser|view in the browser",re.I)).first
        if button.is_visible():button.click()
        else:page.keyboard.press("Escape")
        page.wait_for_timeout(2200)
    if "/incident-lab" not in page.url:
        page.goto(origin+"/aiops-lab/channels/"+channel_name(tid)+"?openInBrowser=true")
    page.get_by_text(info["run"],exact=False).first.wait_for(state="attached")
    page.wait_for_timeout(3000)
    for _ in range(3):
        page.keyboard.press("Escape")
        page.wait_for_timeout(400)
    dismiss=page.get_by_text("No thanks",exact=False).first
    if dismiss.is_visible():
        dismiss.click()
        page.wait_for_timeout(1300)
    assert not dismiss.is_visible()
    assert info["evidence"] in page.locator("body").inner_text()
    assert urlsplit(page.url).path.endswith("/"+channel_name(tid))
    return channel_id if app=="glpi" else (info["run"],channel_name(tid))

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
    assert json.loads(Path(ext,"manifest.json").read_text())["version"]=="1.5.1"
    with pw.chromium.launch_persistent_context(str(root/"bot-profile"),channel="chromium",headless=False,args=["--disable-save-password-bubble","--disable-features=PasswordLeakDetection,PasswordManagerOnboarding","--disable-extensions-except="+ext,"--load-extension="+ext],viewport={"width":1920,"height":1080},service_workers="allow") as browser:
        browser.on("weberror",lambda error:print("browser",str(error.error)[:140],flush=True))
        browser.add_init_script("""window.inputLog=[]; for(const key of ['pointerdown','mousedown','mouseup','click','keydown'])window.addEventListener(key,e=>{if(location.pathname==='/front/ticket.form.php')window.inputLog.push([key,e.target.id,e.composedPath()[0].id,e.isTrusted])},true)""")
        page=browser.pages[0]
        page.on("console",lambda msg:print("console",msg.type,msg.text[:120],flush=True) if msg.type=="error" and "TypeError" in msg.text else None)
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
            raw=page.screenshot()
            out=root/"approved"
            (out/(app+".png")).write_bytes(raw)
            (out/"receipt.json").write_text(json.dumps(dict(app=app,marker=marker,subject=subject,
                sha=os.environ["GITHUB_SHA"],sha256=hashlib.sha256(raw).hexdigest(),
                synthetic=True,production_authorized=False)))
            if app=="glpi":
                s3_tickets(page)
            if app=="mattermost":
                page.locator("#launch").click()
                page.locator("#propose").click()
                page.locator("#reason").fill("Vérifier le stockage sans modifier le ticket")
                page.screenshot(path=str(out/"hitl-mattermost.png"),animations="disabled")
        except Exception:
            for current in browser.pages:
                if current.locator("#gamma-assistant").count():
                    print("Widget state",current.locator("#gamma-assistant").evaluate("""e=>['scope','launch','status','propose','review'].map(k=>{
                        const n=e.shadowRoot.getElementById(k);return [k,n.hidden,n.disabled,k==='review'?'':n.textContent.slice(0,40)]})"""))
            print("page", urlsplit(page.url).path[:20], "dialogs",
                  page.locator('[role="dialog"]:visible').count(),flush=True)
            raise
