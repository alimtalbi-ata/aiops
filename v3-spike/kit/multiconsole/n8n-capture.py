"""Capture actual imported workflow and one bounded replay via native n8n UI."""
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import time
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
    run_path=f"/rest/workflows/{wid}/run"
    blocked=[]
    forwarded=0
    partial=root/"canvas-checkpoint"
    partial.mkdir(exist_ok=False)
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True)
        try:
            ctx=browser.new_context(viewport={"width":1920,"height":1080},device_scale_factor=1,
                                    locale="en-US",timezone_id="UTC",service_workers="block",accept_downloads=False)
            # Liveness is not database readiness. Only retry the read-only probe.
            # Do not retry owner creation: a failed response may follow a write.
            deadline=time.monotonic()+60
            while True:
                ready=ctx.request.get(origin+"/healthz/readiness",timeout=3000,max_redirects=0)
                status=ready.status
                ready.dispose()
                if status==200:
                    break
                require(time.monotonic()<deadline,"n8n readiness HTTP "+str(status))
                time.sleep(2)
            # One ephemeral owner, created by native setup on this new private SQLite store.
            pwd="V3Lab!"+secrets.token_hex(24)
            response=ctx.request.post(origin+"/rest/owner/setup",data={"email":"owner@example.invalid",
                "firstName":"AIOPS","lastName":"LAB","password":pwd},timeout=30000,max_redirects=0)
            del pwd
            # Never log or persist the body: setup may return session/user data.
            setup_status=response.status
            setup_ok=response.ok
            response.dispose()
            require(setup_ok,"n8n owner setup failed HTTP "+str(setup_status))
            print("n8n owner setup HTTP "+str(setup_status),flush=True)
            phase="view"
            def fence(route):
                nonlocal forwarded
                q=route.request
                u=urlsplit(q.url)
                manual=phase=="execute" and forwarded==0 and q.method=="POST" and u.path==run_path
                if (u.scheme,u.netloc)==("http",host) and (q.method in ("GET","HEAD") or manual):
                    if manual:
                        forwarded+=1
                    route.continue_()
                else:
                    blocked.append({"method":q.method,"local":u.netloc==host,"path":u.path[:120] if u.netloc==host else None})
                    route.abort()
            ctx.route("**/*",fence)
            # Native n8n requires its same-origin push connection for manual execution.
            def socket_fence(ws):
                u=urlsplit(ws.url)
                if (u.scheme,u.netloc,u.path)==("ws",host,"/rest/push"):
                    ws.connect_to_server()
                else:
                    ws.close()
            ctx.route_web_socket("**/*",socket_fence)
            page=ctx.new_page()
            response=page.goto(origin+"/workflow/"+wid,wait_until="domcontentloaded")
            require(response is not None and response.ok and urlsplit(page.url).netloc==host,"workflow navigation")
            page.get_by_text("Manual LAB trigger",exact=True).first.wait_for(timeout=45000)
            page.get_by_text(node,exact=True).first.wait_for(timeout=30000)
            graph=page.screenshot(animations="disabled")
            require(graph.startswith(b"\x89PNG\r\n\x1a\n"),"canvas PNG")
            (partial/"n8n-workflow.png").write_bytes(graph)
            (partial/"receipt.json").write_text(json.dumps({
                "classification":"V3_NATIVE_N8N_CANVAS_ONLY","result":"PASS",
                "source_sha":receipt["source_sha"],"workflow_id":wid,
                "capture_sha256":hashlib.sha256(graph).hexdigest(),
                "viewport":[1920,1080],"execution_result_qualified":False,
                "production_authorized":False},sort_keys=True)+"\n")
            # Official native workflow shortcut, no forced click or direct API call.
            # n8n 2.40.6 workflows.store.ts scopes POST to the exact workflow ID.
            phase="execute"
            try:
                with page.expect_response(lambda resp: resp.request.method=="POST"
                        and urlsplit(resp.url).netloc==host
                        and urlsplit(resp.url).path==run_path,timeout=30000) as pending:
                    page.keyboard.press("Control+Enter")
            except Exception:
                print(json.dumps({"forwarded":forwarded,"blocked":blocked[:30]},sort_keys=True),flush=True)
                raise
            require(pending.value.ok and forwarded==1,"one native execution request")
            phase="view"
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
        "production_authorized":False,"gateway_replay_verified":False,"execution_requests_forwarded":forwarded},sort_keys=True)+"\n")


if __name__=="__main__":
    main()
