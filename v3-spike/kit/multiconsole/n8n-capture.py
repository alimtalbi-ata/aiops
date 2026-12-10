"""Capture actual imported workflow and one bounded replay via native n8n UI."""
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import sys
from urllib.parse import urlsplit
from playwright.sync_api import Error as PlaywrightError, sync_playwright


def require(ok,message):
    if not ok:
        raise RuntimeError(message)


OWNER_EMAIL = "owner@example.com"


def native_auth(request, origin, path, data, stage):
    # Return only a stage and HTTP status; never surface headers or credentials.
    try:
        response = request.post(origin + path, data=data, timeout=30000, max_redirects=0)
    except PlaywrightError:
        raise RuntimeError(stage + " transport failure") from None
    require(response.ok, stage + " HTTP " + str(response.status))


def save_private_password(path, password):
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "w", encoding="ascii") as f:
        f.write(password)


def fresh_capture_session(request, origin, secret):
    require(secret.is_file() and not secret.is_symlink()
            and secret.stat().st_uid == os.getuid()
            and not secret.stat().st_mode & 0o077, "private owner credential required")
    try:
        password = secret.read_text(encoding="ascii")
        require(re.fullmatch(r"V3Lab![a-f0-9]{48}", password), "invalid private owner credential")
        native_auth(request, origin, "/rest/login",
                    {"emailOrLdapLoginId": OWNER_EMAIL, "password": password}, "native owner login")
    finally:
        secret.unlink()


def main():
    require(os.environ.get("GITHUB_ACTIONS")=="true" and
            os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted" and os.getuid()!=0,"disposable CI required")
    root=Path(os.environ["RUNNER_TEMP"])/"n8n-proof"
    private=Path(os.environ["RUNNER_TEMP"])/"n8n-private"
    require(private.is_dir() and not private.is_symlink() and private.stat().st_uid==os.getuid()
            and not private.stat().st_mode & 0o077,"private workspace")
    secret=private/"capture-owner-secret"
    port=int(os.environ["V3_N8N_UI_PORT"])
    require(1024<=port<=65535 and port not in (7770,7777,7790),"loopback only")
    origin=f"http://127.0.0.1:{port}"
    host=urlsplit(origin).netloc
    if sys.argv[1:]==["setup"]:
        require(not secret.exists() and not secret.is_symlink(),"fresh private owner credential")
        with sync_playwright() as pw:
            browser=pw.chromium.launch(headless=True)
            try:
                ctx=browser.new_context(service_workers="block",accept_downloads=False)
                settings=ctx.request.get(origin+"/rest/settings",timeout=10000,max_redirects=0)
                require(settings.ok,"n8n settings HTTP "+str(settings.status))
                password = "V3Lab!" + secrets.token_hex(24)
                native_auth(ctx.request, origin, "/rest/owner/setup",
                            {"email": OWNER_EMAIL, "firstName": "AIOPS", "lastName": "LAB",
                             "password": password}, "native owner setup")
                save_private_password(secret, password)
            finally:
                browser.close()
        return
    require(not sys.argv[1:], "unexpected capture arguments")
    receipt=json.loads((root/"receipt.json").read_text())
    require((receipt["classification"]=="V3_N8N_REAL_SOURCE_LAB_INTAKE_ONLY" or
             (receipt["classification"]=="V3_N8N_SINGLE_SYNTHETIC_SOURCE_SEED" and
              os.environ.get("GITHUB_REF_NAME")=="archive/v3-e17-oci-delivery-20261210")) and receipt["result"]=="PASS" and
            receipt["source_sha"]==os.environ["GITHUB_SHA"],"intake receipt")
    rid=receipt["cases"][0]["run_id"]
    require(re.fullmatch(r"RUN-[A-F0-9]{16}",rid),"Run identity")
    wid="V3N8NWORKFLOW001"
    # n8n 2.40.6 binds manual execution to the exact stored workflow ID.
    run_path=f"/rest/workflows/{wid}/run"
    node="Create canonical DEMO incident and Run"
    blocked=[]
    forwarded=0
    partial=root/"canvas-checkpoint"
    partial.mkdir(exist_ok=False)
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True)
        try:
            ctx=browser.new_context(viewport={"width":1920,"height":1080},device_scale_factor=1,
                                    locale="en-US",timezone_id="UTC",service_workers="block",accept_downloads=False)
            # The UI service was stopped for the CLI imports. Establish a new
            # authenticated session using the native owner sign-in; do not
            # assume the setup cookie survived the service lifecycle.
            fresh_capture_session(ctx.request, origin, secret)
            print("native n8n: owner login passed", flush=True)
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
            # Reuse the qualified native canvas push boundary (d486f5d8).
            def push_fence(ws):
                u=urlsplit(ws.url)
                if (u.scheme,u.netloc,u.path)!=("ws",host,"/rest/push"):
                    blocked.append({"method":"WS","local":u.netloc==host,"path":None})
                    ws.close()
                    return
                ws.on_message(lambda message: blocked.append({"method":"WS_MESSAGE","local":True,"path":None}))
                ws.connect_to_server()
            ctx.route_web_socket("**/*",push_fence)
            probe=ctx.request.get(origin+"/rest/workflows/"+wid,timeout=10000,max_redirects=0)
            require(probe.ok,"native workflow read HTTP "+str(probe.status))
            print("native n8n: protected workflow read passed", flush=True)
            data=probe.json().get("data",{})
            require(data.get("id")==wid and {"Manual LAB trigger",node} <=
                    {n.get("name") for n in data.get("nodes",[]) if isinstance(n,dict)},
                    "native workflow identity and nodes")
            page=ctx.new_page()
            page.add_init_script("""(() => {
              window.__labNativeClick = 0;
              document.addEventListener('click', event => {
                if (event.isTrusted && event.target instanceof Element &&
                    event.target.closest('[data-test-id="execute-workflow-button"]')) {
                  window.__labNativeClick++;
                }
              }, true);
            })();""")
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
            # The pinned n8n build passed this trusted, hit-tested canvas
            # activation on the inert workflow (run 47472834315).
            button=page.locator('[data-test-id="execute-workflow-button"]')
            require(button.count()==1 and button.is_visible() and button.is_enabled(),"native canvas execute button")
            print("native n8n: testing canvas pointer target", flush=True)
            button.click(trial=True,timeout=10000)
            phase="execute"
            print("native n8n: canvas hit-test passed, awaiting native execution", flush=True)
            try:
                with page.expect_response(lambda resp: resp.request.method=="POST"
                        and urlsplit(resp.url).netloc==host
                        and urlsplit(resp.url).path==run_path,timeout=30000) as pending:
                    button.click(timeout=10000)
            finally:
                phase="view"
                trusted_clicks=page.evaluate("() => window.__labNativeClick ?? 0")
                print(f"native n8n: trusted canvas clicks={trusted_clicks}; native POST forwarded={forwarded}", flush=True)
            require(pending.value.ok and trusted_clicks==1 and forwarded==1,"one trusted canvas activation and native request")
            print("native n8n: one native execution accepted, awaiting output", flush=True)
            node_root = page.locator('[data-test-id="canvas-node"][data-node-name='+json.dumps(node)+']')
            node_root.wait_for(timeout=15000)
            require(node_root.count()==1,"unique native intake node root")
            node_root.dblclick(trial=True,timeout=8000)
            node_root.dblclick(timeout=8000)
            output = page.locator('[data-test-id="output-panel"]')
            output.wait_for(timeout=15000)
            require(output.count()==1,"unique native output panel")
            output.get_by_text(re.compile(r"(?<![A-Z0-9])"+re.escape(rid)+r"(?![A-Z0-9])")).first.wait_for(timeout=30000)
            require(output.is_visible(),"native output is visible at capture")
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
