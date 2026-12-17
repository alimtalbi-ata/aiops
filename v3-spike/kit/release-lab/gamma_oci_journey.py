"""Exercise one disposable Enterprise install after its normal startup checks."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright, expect
from oci_transport import require

ORIGINAL = "9bd10e960f4748d0f429069b0bc69a4113d7bd17cf4bdda3fdd11acf747cd7f9"
IMAGE = "sha256:0a9363e368cfc5b7aadaefc9f17512eba3667dc5d0416ff211ae87e6855d7d1d"
TARGET = "/lab/vertical/operator.html"


def exercise(compose, env, bundle, out, ids, docker, gamma, counts):
    require(os.getenv("GITHUB_REF_NAME") == "qa/v3-gamma-enterprise-oci-journey-20261216"
            and os.getenv("RUNNER_ENVIRONMENT") == "github-hosted"
            and "name=rootless" in docker("info", "--format", "{{json .SecurityOptions}}"),
            "disposable UI campaign only")
    base = ids["gamma"]["container_id"]
    def html_hash(cid):
        return docker("exec", cid, "python", "-c",
                      "import hashlib;print(hashlib.sha256(open('/lab/vertical/operator.html','rb').read()).hexdigest())")
    require(html_hash(base) == ORIGINAL and ids["gamma"]["image_id"] == IMAGE, "packaged operator mismatch")
    root = Path(__file__).resolve().parents[2]
    page = root / "vertical/operator.html"
    overlay = root / "kit/release-lab/compose.gamma-ux.yml"
    require(page.is_file() and not page.is_symlink() and overlay.is_file(), "UI files missing")
    sha = hashlib.sha256(page.read_bytes()).hexdigest()
    require(sha != ORIGINAL, "operator unchanged")
    css = page.with_name("operator.css")
    handler = page.with_name("http_demo.py")
    def server_hash(container):
        return docker("exec", container, "python", "-c",
                      "import hashlib;print(hashlib.sha256(open('/lab/vertical/http_demo.py','rb').read()).hexdigest())")
    require(server_hash(base)=="1efd3b1b1b81a3bcfa1b054ee5067ec53974ac547cff369711d2d9d6b6eada85", "unknown base handler")
    require(sha=="43273270019d592166f1edaab2592546338efdb99ca7882b86dfdb3fc12ee65f"
            and hashlib.sha256(css.read_bytes()).hexdigest()=="943086bc19695dbbc5e1368f4ed7cefaa7a20b7e25503642b158ea003d6124d1"
            and hashlib.sha256(handler.read_bytes()).hexdigest()=="6e589c570de41e7f2c3c361ca746096a35f0ee1492fe792fd55ea4bd27906b3e"
            and not css.is_symlink() and not handler.is_symlink(), "unexpected candidate")
    args = [*compose, "-f", str(overlay)]
    def invoke(*cmd):
        return subprocess.check_output([*args,*cmd], cwd=bundle,
            env=dict(env,GAMMA_UI_HTML=str(page),GAMMA_UI_HTTP=str(handler),GAMMA_UI_CSS=str(css)), timeout=240, stderr=subprocess.PIPE)
    before = counts()
    invoke("up","-d","--no-deps","--no-build","--pull","never","--wait","--wait-timeout","120","gamma")
    cid = invoke("ps","-q","gamma").decode().strip()
    info, = json.loads(docker("inspect",cid))
    mount, = [v for v in info["Mounts"] if v["Destination"]==TARGET]
    require(cid != base and info["Image"] == IMAGE and info["HostConfig"]["ReadonlyRootfs"]
            and mount["RW"] is False and mount["Source"]==str(page)
            and info["State"]["Health"]["Status"]=="healthy" and html_hash(cid)==sha,
            "unverified GAMMA mount")
    for file in (css,handler):
        extra, = [v for v in info["Mounts"] if v["Destination"]=="/lab/vertical/"+file.name]
        require(extra["Source"]==str(file) and extra["RW"] is False,"unexpected bind")
    require(server_hash(cid)=="6e589c570de41e7f2c3c361ca746096a35f0ee1492fe792fd55ea4bd27906b3e","handler mismatch")
    require("http://"+invoke("port","gamma","18080").decode().strip()==gamma
            and urlsplit(gamma).hostname=="127.0.0.1", "loopback only")
    for role,original in ids.items():
        if role!="gamma":
            require(invoke("ps","-q",role).decode().strip()==original["container_id"],"other service replaced")
    ui = out/"gamma-ux"
    ui.mkdir()
    shots = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        p = browser.new_page(viewport={"width":1440,"height":900})
        p.set_default_timeout(12000)
        errors, posts = [], []
        p.on("pageerror", lambda e: errors.append(type(e).__name__))
        p.on("request", lambda r: posts.append(urlsplit(r.url).path) if r.method!="GET" else None)
        def shot(name):
            path = ui/(name+".png")
            p.screenshot(path=str(path),animations="disabled")
            shots.append({"name":name,"sha256":hashlib.sha256(path.read_bytes()).hexdigest()})
        def focus(selector):
            p.locator(selector).evaluate("e=>e.scrollIntoView({block:'start',behavior:'instant'})")
        try:
            with p.expect_response(lambda r:r.url==gamma+"/operator.css") as style:
                p.goto(gamma+"/",wait_until="networkidle")
            require(style.value.ok and style.value.body()==css.read_bytes(), "stylesheet integrity")
            require(p.request.get(gamma+"/operator.css",headers={"Origin":"http://foreign.invalid"}).status==403,
                    "foreign origin accepted")
            expect(p.locator("[data-ux='1']")).to_be_disabled()
            expect(p.locator("#ld-result")).to_be_visible()
            p.locator("a[href='#learn-desk']").first.click()
            p.locator("#ld-redis").click()
            expect(p.locator("#ld-source")).to_have_text("RUN-B261D76B29354398")
            focus("#learn-desk")
            shot("01-archives")
            p.locator("#ld-query").fill("RUN-0000000000000000")
            p.locator("#ld-query").press("Enter")
            expect(p.locator("#ld-result")).to_be_hidden()
            expect(p.locator("#ld-proof")).to_be_empty()
            require(not posts and counts()==before,"historical view wrote data")
            p.locator("a[href='#operator-overview']").first.click()
            with p.expect_response(lambda r:r.url.endswith("/api/v1/ingest/create")) as created:
                p.locator("#overview-create").click()
            require(created.value.ok,"LAB publication")
            publication = created.value.json()
            rid = publication["core"]["run"]["run_id"]
            require(publication["production_authorized"] is False and publication["core"]["policy"]=="DENY",
                    "unexpected authority")
            expect(p.locator("#overview-identity")).to_contain_text(rid)
            panel = p.locator("#ux-case")
            expect(panel).to_be_visible()
            expect(p.locator("#ux-run")).to_have_text(rid)
            with p.expect_response(lambda r:r.url.endswith("/api/v1/incident-catalog")) as catalogue:
                p.locator("#overview-persisted-refresh").click()
            require(catalogue.value.ok,"catalogue")
            expect(p.locator("#overview-content")).to_be_hidden()
            expect(panel).to_be_hidden()
            expect(p.locator("#ux-run")).to_have_text("")
            expect(p.locator("#ux-counts")).to_have_text("")
            query = p.locator("#queue-query")
            expect(query).to_be_hidden()
            p.locator(".gamma-queue-filter-panel > summary").click()
            expect(query).to_be_editable()
            expect(query).to_be_visible()
            p.locator("#queue-query").fill("NO-MATCH-000")
            expect(p.locator("#queue-view tbody button")).to_have_count(0)
            p.locator("#ux-reset").click()
            expect(query).to_have_value("")
            expect(query).to_be_focused()
            expect(p.locator("#queue-view tbody button")).to_have_count(1)
            p.locator("#queue-query").fill(rid)
            expect(p.locator("#queue-view tbody button")).to_have_count(1)
            focus("#operator-overview")
            shot("02-file")
            p.locator("#queue-view tbody button").click()
            expect(p.locator("#overview-identity")).to_contain_text(rid)
            expect(p.locator("#overview-evidence li")).to_have_count(4)
            for ev in publication["stored_evidence"]:
                expect(p.locator("#overview-evidence")).to_contain_text(ev["evidence_id"])
            for i in range(1,5):
                step=p.locator(f"[data-ux='{i}']")
                step.click()
                expect(step).to_have_attribute("aria-current","step")
                if i==1:
                    shot("03-dossier")
            expect(p.locator("#overview-policy")).to_contain_text("DENY")
            p.set_viewport_size({"width":1920,"height":1080})
            focus("#overview-content")
            shot("04-dossier-large")
            expect(panel).to_be_visible()
            expect(p.locator("#ux-run")).to_have_text(rid)
            expect(p.locator("#ux-counts")).to_contain_text("4 preuves")
            shortcuts = panel.get_by_role("button")
            expect(shortcuts).to_have_count(5)
            keyboard = []
            requests = []
            def record(request):
                requests.append(request.method)
            p.on("request", record)
            for index, name in enumerate(("file","diagnostic","decision","verification","learn")):
                button = shortcuts.nth(index)
                button.press("Enter")
                expect(button).to_have_attribute("aria-current","step")
                expect(p.locator(f"[data-ux='{index}']")).to_have_attribute("aria-current","step")
                expect(p.locator("#ux-run")).to_have_text(rid)
                require(p.evaluate("document.activeElement.tabIndex===-1 && !!document.activeElement.closest('#operator-overview')"),
                        "missing destination focus")
                path = ui / ("sidebar-"+name+".png")
                p.screenshot(path=str(path), animations="disabled")
                keyboard.append({"name":name,"sha256":hashlib.sha256(path.read_bytes()).hexdigest()})
            p.remove_listener("request", record)
            require(not requests,"unexpected sidebar traffic")
            require(not errors and posts==["/api/v1/ingest/create"],"unexpected client activity")
            require(counts()["aiops_runs_total"]==before["aiops_runs_total"]+1,"unexpected run count")
            report=dict(css_sha256=hashlib.sha256(css.read_bytes()).hexdigest(),
                        http_sha256=server_hash(cid),foreign_origin_denied=True,
                        result="PASS",source_sha=os.environ["GITHUB_SHA"],base_image=IMAGE,
                        original_html_sha256=ORIGINAL,overlay_html_sha256=sha,run_id=rid,
                        evidence_count=4,synthetic=True,production_authorized=False,
                        sidebar_screenshots=keyboard,sidebar_requests=len(requests),selection_cleared=True,
                        worker_action_requested=False,non_get=posts,screenshots=shots)
            (ui/"report.json").write_text(json.dumps(report,indent=2)+"\n")
            return rid, [ev["evidence_id"] for ev in publication["stored_evidence"]]
        except Exception:
            shot("failure")
            raise
        finally:
            browser.close()
