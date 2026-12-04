"""Capture actual imported workflow and one bounded replay via native n8n UI."""
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright


def require(ok,message):
    if not ok:
        raise RuntimeError(message)


def main():
    require(os.environ.get("GITHUB_ACTIONS")=="true" and
            os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted" and os.getuid()!=0,"disposable CI required")
    root=Path(os.environ["RUNNER_TEMP"])/"n8n-proof"
    receipt=json.loads((root/"receipt.json").read_text())
    require(receipt["classification"]=="V3_N8N_REAL_SOURCE_LAB_INTAKE_ONLY" and receipt["result"]=="PASS" and
            receipt["source_sha"]==os.environ["GITHUB_SHA"],"intake receipt")
    rid=receipt["cases"][0]["run_id"]
    require(re.fullmatch(r"RUN-[A-F0-9]{16}",rid),"Run identity")
    port=int(os.environ["V3_N8N_UI_PORT"])
    require(1024<=port<=65535 and port not in (7770,7777,7790),"loopback only")
    origin=f"http://127.0.0.1:{port}"
    host=urlsplit(origin).netloc
    wid="V3N8NWORKFLOW001"
    node="Create canonical DEMO incident and Run"
    blocked=[]
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True)
        try:
            ctx=browser.new_context(viewport={"width":1920,"height":1080},device_scale_factor=1,
                                    locale="en-US",timezone_id="UTC",service_workers="block",accept_downloads=False)
            # One ephemeral owner, created by native setup on this new private SQLite store.
            pwd="V3Lab!"+secrets.token_hex(24)
            response=ctx.request.post(origin+"/rest/owner/setup",data={"email":"owner@example.invalid",
                "firstName":"AIOPS","lastName":"LAB","password":pwd},timeout=30000,max_redirects=0)
            require(response.ok,"n8n owner setup failed")
            del pwd
            phase="view"
            def fence(route):
                q=route.request
                u=urlsplit(q.url)
                manual=phase=="execute" and q.method=="POST" and u.path=="/rest/workflows/run"
                if (u.scheme,u.netloc)==("http",host) and (q.method in ("GET","HEAD") or manual):
                    route.continue_()
                else:
                    blocked.append({"method":q.method,"local":u.netloc==host,"path":u.path[:120] if u.netloc==host else None})
                    route.abort()
            ctx.route("**/*",fence)
            page=ctx.new_page()
            response=page.goto(origin+"/workflow/"+wid,wait_until="domcontentloaded")
            require(response is not None and response.ok and urlsplit(page.url).netloc==host,"workflow navigation")
            page.get_by_text("Manual LAB trigger",exact=True).first.wait_for(timeout=45000)
            page.get_by_text(node,exact=True).first.wait_for(timeout=30000)
            graph=page.screenshot(animations="disabled")
            # Single UI invocation of the already admitted synthetic event. Gateway/SQL
            # identity checked independently after this process, never auto-retry.
            phase="execute"
            page.get_by_role("button",name=re.compile("execute workflow",re.I)).first.click(timeout=30000)
            page.get_by_text(node,exact=True).first.dblclick(timeout=30000)
            page.wait_for_function("rid => document.body.innerText.includes(rid)",arg=rid,timeout=45000)
            result=page.screenshot(animations="disabled")
            require(graph.startswith(b"\x89PNG\r\n\x1a\n") and result.startswith(b"\x89PNG\r\n\x1a\n"),"PNG")
        finally:
            browser.close()
    out=root/"capture"
    out.mkdir(exist_ok=False)
    for name,png in (("n8n-workflow.png",graph),("n8n-result.png",result)):
        (out/name).write_bytes(png)
    (out/"receipt.json").write_text(json.dumps({"classification":"V3_NATIVE_N8N_WORKFLOW_CAPTURE",
        "result":"PASS","source_sha":receipt["source_sha"],"workflow_id":wid,"run_id":rid,
        "viewport":[1920,1080],"captures":{"n8n-workflow.png":hashlib.sha256(graph).hexdigest(),
        "n8n-result.png":hashlib.sha256(result).hexdigest()},"blocked_requests":len(blocked),
        "production_authorized":False,"gateway_replay_verified":False},sort_keys=True)+"\n")


if __name__=="__main__":
    main()
