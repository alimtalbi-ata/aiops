"""Capture actual imported workflow and one bounded replay via native n8n UI."""
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import sys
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
    private=Path(os.environ["RUNNER_TEMP"])/"n8n-private"
    require(private.is_dir() and not private.is_symlink() and private.stat().st_uid==os.getuid()
            and not private.stat().st_mode & 0o077,"private workspace")
    state=private/"browser-state.json"
    port=int(os.environ["V3_N8N_UI_PORT"])
    require(1024<=port<=65535 and port not in (7770,7777,7790),"loopback only")
    origin=f"http://127.0.0.1:{port}"
    host=urlsplit(origin).netloc
    if sys.argv[1:]==["setup"]:
        require(not state.exists(),"fresh private session")
        with sync_playwright() as pw:
            browser=pw.chromium.launch(headless=True)
            try:
                ctx=browser.new_context(service_workers="block",accept_downloads=False)
                # Retry only a read-only readiness probe; owner creation remains single-shot.
                deadline=time.monotonic()+60
                while True:
                    ready=ctx.request.get(origin+"/healthz/readiness",timeout=3000,max_redirects=0)
                    status=ready.status
                    ready.dispose()
                    if status==200:
                        break
                    require(time.monotonic()<deadline,"n8n readiness HTTP "+str(status))
                    time.sleep(2)
                settings=ctx.request.get(origin+"/rest/settings",timeout=10000,max_redirects=0)
                require(settings.ok,"n8n settings HTTP "+str(settings.status))
                response=ctx.request.post(origin+"/rest/owner/setup",data={
                    "email":"owner@example.com","firstName":"AIOPS","lastName":"LAB",
                    "password":"V3Lab!"+secrets.token_hex(24)},timeout=30000,max_redirects=0)
                setup_status=response.status
                setup_ok=response.ok
                response.dispose()
                require(setup_ok,"n8n owner setup HTTP "+str(setup_status))
                ctx.storage_state(path=str(state))
                state.chmod(0o600)
            finally:
                browser.close()
        return
    require(not sys.argv[1:] and state.is_file() and not state.is_symlink()
            and state.stat().st_uid==os.getuid() and not state.stat().st_mode & 0o077,"private session required")
    receipt=json.loads((root/"receipt.json").read_text())
    require((receipt["classification"]=="V3_N8N_INSTALLED_ENTERPRISE_LAB_INTAKE_ONLY" and receipt.get("enterprise_intake_qualified") is True if os.environ.get("V3_N8N_INSTALLED")=="1" else receipt["classification"]=="V3_N8N_REAL_SOURCE_LAB_INTAKE_ONLY") and receipt["result"]=="PASS" and
            receipt["source_sha"]==os.environ["GITHUB_SHA"],"intake receipt")
    rid=receipt["cases"][0]["run_id"]
    require(re.fullmatch(r"RUN-[A-F0-9]{16}",rid),"Run identity")
    wid="V3N8NWORKFLOW001"
    run_path=f"/rest/workflows/{wid}/run"
    node="Create canonical DEMO incident and Run"
    blocked=[]
    forwarded=0
    partial=root/"canvas-checkpoint"
    partial.mkdir(exist_ok=False)
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True)
        try:
            ctx=browser.new_context(storage_state=str(state),viewport={"width":1920,"height":1080},device_scale_factor=1,
                                    locale="en-US",timezone_id="UTC",service_workers="block",accept_downloads=False)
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
            data=probe.json().get("data",{})
            require(data.get("id")==wid and {"Manual LAB trigger",node} <=
                    {n.get("name") for n in data.get("nodes",[]) if isinstance(n,dict)},
                    "native workflow identity and nodes")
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
            # The native keyboard path does not require the legacy button selector.
            require(urlsplit(page.url).netloc==host and urlsplit(page.url).path.rstrip("/")=="/workflow/"+wid,"bound native canvas")
            diagnostic={"classification":"V3_NATIVE_N8N_EXECUTION_DIAGNOSTIC",
                        "source_sha":receipt["source_sha"],"workflow_id":wid,
                        "production_authorized":False,"phase":"hit-test"}
            attempts=[]
            def record(request):
                u=urlsplit(request.url)
                if (u.scheme,u.netloc)==("http",host) and request.method not in ("GET","HEAD") and len(attempts)<30:
                    family="workflow-run" if u.path==run_path else "workflow" if u.path.startswith("/rest/workflows/") else "other"
                    attempts.append({"method":request.method,"route_family":family})
            page.on("request",record)
            try:
                # Native shortcut uses the workflow-specific execution route.
                diagnostic["phase"]="native-shortcut"
                phase="execute"
                with page.expect_response(lambda resp: resp.request.method=="POST"
                        and urlsplit(resp.url).netloc==host
                        and urlsplit(resp.url).path==run_path,timeout=30000) as pending:
                    page.keyboard.press("Control+Enter")
                diagnostic["execution_http"]=pending.value.status
                require(pending.value.ok and forwarded==1,"one native execution request")
                payload=pending.value.json().get("data",{})
                execution_id=str(payload.get("executionId",""))
                require(re.fullmatch(r"[0-9]{1,20}",execution_id),"native execution identity")
                diagnostic["execution_id"]=execution_id
                diagnostic["phase"]="response-verified"
            finally:
                phase="view"
                diagnostic.update(execution_requests_forwarded=forwarded,nonread_attempts=attempts,
                                  blocked_http_count=sum(x["method"] not in ("WS","WS_MESSAGE") for x in blocked),
                                  blocked_websocket_messages=sum(x["method"]=="WS_MESSAGE" for x in blocked))
                (partial/"execution-diagnostic.json").write_text(json.dumps(diagnostic,sort_keys=True,indent=2)+"\n")
            phase="view"
            # Read back the exact execution submitted above, never replay it.
            execution_path=f"/workflow/{wid}/executions/{execution_id}"
            response=page.goto(origin+execution_path,wait_until="domcontentloaded",timeout=30000)
            require(response is not None and response.ok and urlsplit(page.url).netloc==host
                    and urlsplit(page.url).path.rstrip("/")==execution_path,"bound execution history")
            # Verify persisted execution through the native read-only API before UI interaction.
            deadline=time.monotonic()+45
            while True:
                probe=ctx.request.get(origin+f"/rest/executions/{execution_id}",timeout=5000,max_redirects=0)
                status=probe.status
                payload=probe.json() if probe.ok else {}
                require(isinstance(payload,dict),"execution response object")
                # Accept the native bare execution or the REST data envelope,
                # never infer identity from the requested URL.
                candidate=payload.get("data")
                record=payload if "id" in payload else candidate if isinstance(candidate,dict) else {}
                fields=("id","workflowId","status","finished","data","workflowData")
                diagnostic["history_response_shape"]={
                    "root_fields":[k for k in fields if k in payload],
                    "nested_fields":[k for k in fields if isinstance(candidate,dict) and k in candidate],
                    "envelope":"bare" if record is payload else "data" if record else "unknown"}
                probe.dispose()
                diagnostic.update(history_http=status,history_identity=str(record.get("id",""))==execution_id,
                                  history_workflow_bound=record.get("workflowId")==wid,
                                  history_status=record.get("status") if record.get("status") in ("new","running","success","error","waiting","canceled","crashed","unknown") else "UNKNOWN")
                (partial/"execution-diagnostic.json").write_text(json.dumps(diagnostic,sort_keys=True,indent=2)+"\n")
                if status==200 and record.get("status")=="success":
                    require(diagnostic["history_identity"] and diagnostic["history_workflow_bound"],"persisted execution binding")
                    require(rid in json.dumps(record.get("data",{})),"persisted execution Run identity")
                    diagnostic["persisted_run_verified"]=True
                    # Preserve the independently bound API result even if the native UI fails.
                    (partial/"persisted-execution-receipt.json").write_text(json.dumps({
                        "classification":"V3_NATIVE_N8N_PERSISTED_EXECUTION_ONLY",
                        "result":"PASS","source_sha":receipt["source_sha"],
                        "workflow_id":wid,"execution_id":execution_id,"run_id":rid,
                        "execution_status":"success","native_execution_requests":forwarded,
                        "execution_record_sha256":hashlib.sha256(json.dumps(record,sort_keys=True,separators=(",",":")).encode()).hexdigest(),
                        "browser_result_capture_qualified":False,"production_authorized":False
                    },sort_keys=True,indent=2)+"\n")
                    (partial/"execution-diagnostic.json").write_text(json.dumps(diagnostic,sort_keys=True,indent=2)+"\n")
                    break
                require(time.monotonic()<deadline and (status==404 or (status==200 and record.get("status") in ("new","running"))),"persisted execution unavailable")
                time.sleep(2)
            page.reload(wait_until="domcontentloaded",timeout=30000)
            target=page.get_by_text(node,exact=True).first
            try:
                target.wait_for(state="visible",timeout=30000)
                # The read-only history canvas has a selection pane intercepting
                # pointer events. Dispatch the native node event directly; the
                # request fence remains read-only and the Run must appear in UI.
                require(page.get_by_text(node,exact=True).count()==1,"unique history node")
                target.dispatch_event("dblclick",{"bubbles":True,"cancelable":True,"button":0,"detail":2},timeout=5000)
                require(urlsplit(page.url).netloc==host,"native history origin")
            finally:
                diagnostic.update(history_route_bound=urlsplit(page.url).netloc==host and urlsplit(page.url).path.rstrip("/")==execution_path,
                                  history_node_count=target.count())
                (partial/"execution-diagnostic.json").write_text(json.dumps(diagnostic,sort_keys=True,indent=2)+"\n")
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
        "result":"PASS","source_sha":receipt["source_sha"],"workflow_id":wid,"execution_id":execution_id,"run_id":rid,
        "viewport":[1920,1080],"captures":{"n8n-workflow.png":hashlib.sha256(graph).hexdigest(),
        "n8n-result.png":hashlib.sha256(result).hexdigest()},"blocked_requests":len(blocked),
        "production_authorized":False,"gateway_replay_verified":False,"execution_requests_forwarded":forwarded},sort_keys=True)+"\n")


if __name__=="__main__":
    main()
