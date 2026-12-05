"""Native GLPI ticket screenshot, fresh synthetic CI fixture only."""
import hashlib
import json
import os
import re
from pathlib import Path
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def main():
    require(os.environ.get("GITHUB_ACTIONS")=="true" and
            os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted" and os.getuid()!=0,
            "disposable nonroot CI required")
    root=Path(os.environ["RUNNER_TEMP"])/"glpi-proof"
    proof=json.loads((root/"receipt.json").read_text())
    require(proof["classification"]=="V3_NATIVE_GLPI_CANONICAL_PREVIEW_ONLY" and proof["result"]=="PASS" and
            proof["source_sha"]==os.environ["GITHUB_SHA"] and proof["posted"] is False,"native receipt")
    tid=proof["ticket_id"]
    rid=proof["run_id"]
    dynamic=proof.get("dynamic_ingestion_bound") is True
    require(type(tid) is int and tid>0 and ((not dynamic and rid=="RUN-CI-CONTEXT") or
            (dynamic and re.fullmatch(r"RUN-[A-F0-9]{16}",rid)
             and re.fullmatch(r"INC-CI-INGEST-[a-f0-9]{32}",proof["incident_id"]))),"synthetic fixture")
    require(proof["production_authorized"] is False and proof["glpi_readback_unchanged"] is True,"readback fence")
    port=int(os.environ["GLPI_LAB_PORT"])
    require(1024<=port<=65535 and port not in (7770,7777,7790),"loopback port")
    origin=f"http://127.0.0.1:{port}"
    host=urlsplit(origin).netloc
    denied=[]
    forwarded_read_phase_writes=[]
    phase="login"
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True)
        try:
            ctx=browser.new_context(viewport={"width":1920,"height":1080},device_scale_factor=1,
                                    locale="en-US",timezone_id="UTC",service_workers="block",accept_downloads=False)
            def fence(route):
                req=route.request
                u=urlsplit(req.url)
                login_post=(phase=="login" and req.method=="POST" and u.path in ("/front/login.php","/index.php","/"))
                if (u.scheme,u.netloc)==("http",host) and (req.method in ("GET","HEAD") or login_post):
                    if phase=="read" and req.method not in ("GET","HEAD"):
                        forwarded_read_phase_writes.append(req.method)
                        route.abort()
                        return
                    route.continue_()
                else:
                    denied.append({"method":req.method,"local":u.netloc==host,"phase":phase})
                    route.abort()
            ctx.route("**/*",fence)
            ctx.route_web_socket("**/*",lambda ws:ws.close())
            page=ctx.new_page()
            page.goto(origin+"/",wait_until="domcontentloaded")
            # Existing fixture administrator; never used outside the empty disposable LAB.
            form=page.locator("form").filter(has=page.locator('input[type="password"]:visible')).first
            form.locator('input[type="text"]:visible,input[autocomplete="username"]:visible').first.fill("glpi")
            form.locator('input[type="password"]:visible').first.fill("glpi")
            form.locator('button[type="submit"],input[type="submit"]').first.click()
            page.wait_for_url(lambda u: "/front/central.php" in u or "/front/helpdesk.public.php" in u,timeout=30000)
            phase="read"
            response=page.goto(origin+f"/front/ticket.form.php?id={tid}",wait_until="domcontentloaded")
            require(response is not None and response.ok and urlsplit(page.url).netloc==host,"ticket navigation")
            page.wait_for_function("rid => document.body.innerText.includes(rid)",arg=rid,timeout=30000)
            if dynamic:
                page.wait_for_function("iid => document.body.innerText.includes(iid)",arg=proof["incident_id"],timeout=30000)
                page.wait_for_function("() => document.body.innerText.includes('Operational decision: DENY')",timeout=30000)
            page.wait_for_function("() => document.body.innerText.includes('@copilot incident')",timeout=30000)
            # Native GLPI may attempt background POSTs. All are aborted by the fence;
            # the independent post-capture readback must still match exactly.
            require(not forwarded_read_phase_writes,"read-phase write forwarding forbidden")
            png=page.screenshot(animations="disabled")
            require(png.startswith(b"\x89PNG\r\n\x1a\n"),"invalid PNG")
        finally:
            browser.close()
    out=root/"capture"
    out.mkdir(exist_ok=False)
    (out/"glpi-ticket.png").write_bytes(png)
    (out/"receipt.json").write_text(json.dumps({"classification":"V3_NATIVE_GLPI_TICKET_CAPTURE",
       "result":"CAPTURED_PENDING_READBACK","source_sha":proof["source_sha"],"run_id":proof["run_id"],"ticket_id":tid,
       "followup_id":proof["followup_id"],"incident_id":proof["incident_id"],"dynamic_ingestion_bound":dynamic,"viewport":[1920,1080],"capture_sha256":hashlib.sha256(png).hexdigest(),
       "blocked_requests":len(denied),"blocked_local_nonread_requests":sum(x["local"] and x["method"] not in ("GET","HEAD") for x in denied),"business_writes_forwarded":0,"production_authorized":False},sort_keys=True)+"\n")


if __name__=="__main__":
    main()
