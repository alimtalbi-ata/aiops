"""Native GLPI ticket screenshot, fresh synthetic CI fixture only."""
import hashlib
import json
import os
from pathlib import Path
import re
from urllib.parse import urlsplit


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def capture_targets(proof, sha, installed):
    require(proof.get("result")=="PASS" and proof.get("production_authorized") is False,
            "verified native receipt required")
    tid=proof.get("ticket_id")
    require(type(tid) is int and tid>0 and type(proof.get("followup_id")) is int
            and proof["followup_id"]>0,"synthetic fixture ids")
    if installed:
        require(proof.get("classification")=="V3_INSTALLED_GLPI_SYNTHETIC_PROJECTION"
                and proof.get("receiver_sha")==sha and re.fullmatch(r"[a-f0-9]{40}",sha)
                and isinstance(proof.get("receiver_daemon"),str)
                and re.fullmatch(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}",proof["receiver_daemon"])
                and proof.get("rest_readback_unchanged") is True
                and proof.get("execution_submitted") is False and proof.get("copilot_followup_posted") is False,
                "installed GLPI readback required")
        rid,iid=proof.get("run_id"),proof.get("incident_id")
        refs=proof.get("evidence")
        require(isinstance(rid,str) and re.fullmatch(r"RUN-[A-F0-9]{16}",rid)
                and isinstance(iid,str) and re.fullmatch(r"INC-CI-INGEST-[a-f0-9]{32}",iid)
                and type(refs) is dict and len(refs)==2 and all(
                    isinstance(k,str) and re.fullmatch(r"EVD-[A-F0-9]{16}",k)
                    and isinstance(v,str) and re.fullmatch(r"[a-f0-9]{64}",v) for k,v in refs.items()),
                "exact installed incident and evidence required")
        return tid,[rid,iid,*(f"{key}={value}" for key,value in sorted(refs.items()))]
    require(proof.get("classification")=="V3_NATIVE_GLPI_CANONICAL_PREVIEW_ONLY"
            and proof.get("source_sha")==sha and proof.get("posted") is False
            and proof.get("run_id")=="RUN-CI-CONTEXT","source GLPI preview required")
    return tid,["RUN-CI-CONTEXT","@copilot incident"]


def route_policy(url,method,host,phase,installed,login_seen):
    u=urlsplit(url)
    local=(u.scheme,u.netloc)==("http",host)
    if not local:
        return "BLOCK_NONLOCAL"
    if method in ("GET","HEAD"):
        return "READ"
    if phase=="login" and method=="POST" and u.path in ("/front/login.php","/index.php","/") and (
            not installed or login_seen==0):
        return "LOGIN"
    return "BLOCK_LOCAL"


def capture(proof,port,out,*,installed=False,recheck=None):
    require(os.environ.get("GITHUB_ACTIONS")=="true" and
            os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted" and os.getuid()!=0,
            "disposable nonroot CI required")
    if installed:
        require(os.environ.get("GITHUB_REF_NAME")=="v3-spike/po-business-oci-stage-20261204"
                and out==Path("/tmp/aiops-v3-rootless-ci/receiver-captures/glpi")
                and callable(recheck),
                "installed GLPI capture must stay in the disposable receiver")
    sha=os.environ["GITHUB_SHA"]
    tid,markers=capture_targets(proof,sha,installed)
    require(1024<=port<=65535 and port not in (7770,7777,7790),"loopback port")
    origin=f"http://127.0.0.1:{port}"
    host=urlsplit(origin).netloc
    denied=[]
    login_seen=0
    phase="login"
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True)
        try:
            ctx=browser.new_context(viewport={"width":1920,"height":1080},device_scale_factor=1,
                                    locale="en-US",timezone_id="UTC",service_workers="block",accept_downloads=False)
            def fence(route):
                nonlocal login_seen
                req=route.request
                decision=route_policy(req.url,req.method,host,phase,installed,login_seen)
                if decision in ("READ","LOGIN"):
                    if decision=="LOGIN":
                        login_seen+=1
                    route.continue_()
                else:
                    denied.append(decision)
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
            page.wait_for_function("""(markers) => {
                const visibleValues = Array.from(document.querySelectorAll("textarea"))
                  .filter(e => e.getClientRects().length && getComputedStyle(e).visibility === "visible")
                  .map(e => e.value).join("\\n");
                const text = document.body.innerText + "\\n" + visibleValues;
                return markers.every(marker => text.includes(marker));
            }""",arg=markers,timeout=30000)
            require(page.locator('input[type="password"]:visible').count()==0,"login not dismissed")
            if installed:
                require(login_seen==1,"one LAB login required")
            else:
                require("BLOCK_LOCAL" not in denied,"local write attempted")
            png=page.screenshot(animations="disabled")
            require(png.startswith(b"\x89PNG\r\n\x1a\n"),"invalid PNG")
        finally:
            browser.close()
    if installed:
        require(recheck() is True,"unchanged GLPI ticket required after capture")
    out.mkdir(parents=installed,exist_ok=False)
    (out/"glpi-ticket.png").write_bytes(png)
    receipt={"classification":"V3_NATIVE_GLPI_TICKET_CAPTURE",
        "result":"PASS","source_sha":sha,"run_id":proof["run_id"],"ticket_id":tid,
        "followup_id":proof["followup_id"],"viewport":[1920,1080],"capture_sha256":hashlib.sha256(png).hexdigest(),
        "blocked_requests":len(denied),"business_writes_forwarded":0,"production_authorized":False}
    if installed:
        receipt.update(classification="V3_INSTALLED_GLPI_TICKET_CAPTURE",
                       receiver_daemon=proof["receiver_daemon"],incident_id=proof["incident_id"],
                       evidence=proof["evidence"],readback_after_capture=True,
                       blocked_local_writes=denied.count("BLOCK_LOCAL"))
    (out/"receipt.json").write_text(json.dumps(receipt,sort_keys=True)+"\n")


def main():
    require(os.environ.get("GITHUB_ACTIONS")=="true" and
            os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted" and os.getuid()!=0,
            "disposable nonroot CI required")
    root=Path(os.environ["RUNNER_TEMP"])/"glpi-proof"
    proof=json.loads((root/"receipt.json").read_text())
    capture(proof,int(os.environ["GLPI_LAB_PORT"]),root/"capture")


if __name__=="__main__":
    main()
