"""Native n8n canvas only, with a fresh disposable owner after CLI execution.

No second manual execution, no pinData or injected execution result.
CLI proof is separate; the screenshot proves the imported workflow.
"""
import base64
import hashlib
import json
import re
import struct
from named_e17_glpi_projection import require

SCRIPT=r"""import base64,json,os,sys,time
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright
wid,rid,title,reader=sys.argv[1:]
origin="http://127.0.0.1:5678"
host="127.0.0.1:5678"
password=os.environ["E17_N8N_OWNER_PASSWORD"]
email="owner@example.com"
def phase(name):print("E17_N8N_UI_PHASE:"+name,flush=True)
phase("PLAYWRIGHT")
with sync_playwright() as pw:
    browser=pw.chromium.launch(args=["--no-sandbox"])
    ctx=browser.new_context(viewport={"width":1920,"height":1080},device_scale_factor=1,
                           locale="en-US",timezone_id="UTC",service_workers="block",accept_downloads=False)
    phase("SETTINGS")
    for i in range(60):
        try:
            if ctx.request.get(origin+"/rest/settings",timeout=3000,max_redirects=0).ok:break
        except Exception:pass
        time.sleep(2)
    else: raise RuntimeError("n8n settings readiness")
    # This database has never had a configured UI owner. The CLI has already
    # finished; use the native bootstrap response in this same context.
    phase("OWNER_SETUP")
    response=ctx.request.post(origin+"/rest/owner/setup",data={"email":email,
        "firstName":"AIOPS","lastName":"LAB","password":password},timeout=30000,max_redirects=0)
    if not response.ok:
        phase("OWNER_SETUP_HTTP_"+str(response.status))
        raise RuntimeError("native owner setup rejected")
    phase("OWNER_SESSION")
    # Bootstrap may create the owner without establishing a browser session.
    # In that case perform one normal native login, never inject a cookie.
    def has_owner_cookie():
        return any(cookie["name"]=="n8n-auth" and cookie.get("value")
                   for cookie in ctx.cookies(origin))
    if not has_owner_cookie():
        phase("OWNER_LOGIN")
        response=ctx.request.post(origin+"/rest/login",
            data={"emailOrLdapLoginId":email,"password":password},
            timeout=30000,max_redirects=0)
        if not response.ok:
            phase("OWNER_LOGIN_HTTP_"+str(response.status))
            raise RuntimeError("native owner login rejected")
        phase("OWNER_LOGIN_SESSION")
    assert has_owner_cookie(),"native owner session missing"
    blocked=[]
    def fence(route):
        q=route.request;u=urlsplit(q.url)
        if (u.scheme,u.netloc)==("http",host) and q.method in ("GET","HEAD"):
            route.continue_()
        else:
            blocked.append(q.method);route.abort()
    ctx.route("**/*",fence)
    def push_fence(ws):
        u=urlsplit(ws.url)
        if (u.scheme,u.netloc,u.path)!=("ws",host,"/rest/push"):
            ws.close();return
        ws.on_message(lambda message:None)
        ws.connect_to_server()
    phase("PUSH_FENCE")
    ctx.route_web_socket("**/*",push_fence)
    phase("WORKFLOW_API")
    response=ctx.request.get(origin+"/rest/workflows/"+wid,timeout=10000,max_redirects=0)
    assert response.ok,"workflow native API"
    data=response.json()["data"]
    phase("WORKFLOW_IDENTITY")
    assert data["id"]==wid and data["name"]==title and data["active"] is False
    phase("NODE_INVENTORY")
    nodes=data["nodes"]
    assert len(nodes)==2 and {n["name"] for n in nodes}=={"Manual LAB trigger",reader}
    node=next(n for n in nodes if n["name"]==reader)
    phase("READ_NODE_CONTRACT")
    # GET is the native HTTP Request node default; import may omit it.
    assert node["parameters"].get("method","GET")=="GET" and node["parameters"]["url"]=="http://e17-handoff:8188/v3/lab/runs/"+rid
    phase("NAVIGATION")
    page=ctx.new_page()
    response=page.goto(origin+"/workflow/"+wid,wait_until="domcontentloaded")
    assert response is not None and response.ok and urlsplit(page.url).netloc==host
    phase("TRIGGER_VISIBLE")
    page.get_by_text("Manual LAB trigger",exact=True).first.wait_for(state="visible",timeout=45000)
    phase("READER_VISIBLE")
    page.get_by_text(reader,exact=True).first.wait_for(state="visible",timeout=30000)
    phase("PAGE_IDENTITY")
    assert urlsplit(page.url).path=="/workflow/"+wid
    phase("SCREENSHOT")
    raw=page.screenshot(animations="disabled",full_page=False)
    print(json.dumps({"workflow_id":wid,"run_id":rid,"blocked_requests":len(blocked),
                      "png":base64.b64encode(raw).decode("ascii")}))
    browser.close()
"""

def journey(docker, root, cid, browser, owner_env, receipt, workflow):
    require(re.fullmatch(r"[a-f0-9]{64}",cid),"native UI identity")
    wid=workflow["id"];rid=receipt["run_id"];title=workflow["name"]
    row,=json.loads(docker("inspect","--type","container",cid))
    require(row["State"]["Running"] and not row["HostConfig"]["PortBindings"]
            and not row["HostConfig"]["Privileged"],"private native UI")
    name="v3-e17-n8n-canvas-browser"
    require(not docker("ps","-aq","--filter","name=^/"+name+"$").strip(),"existing browser")
    docker("create","--name",name,"--network","container:"+cid,"--pull","never","--user","1000:1000",
           "--read-only","--cap-drop","ALL","--security-opt","no-new-privileges:true",
           "--shm-size","256m","--tmpfs","/tmp:rw,nosuid,nodev,size=512m,mode=1777","-e","HOME=/tmp",
           "--env-file",owner_env,"--entrypoint","python",browser,"-B","-c",SCRIPT,
           wid,rid,title,workflow["nodes"][1]["name"])
    try:
        b,=json.loads(docker("inspect","--type","container",name))
        require(b["Image"]==browser and b["HostConfig"]["NetworkMode"]=="container:"+cid
                and b["HostConfig"]["ReadonlyRootfs"] and not b["HostConfig"]["Privileged"]
                and not any(m["Type"]=="bind" for m in b["Mounts"]),"browser scope")
        allowed={"PLAYWRIGHT","SETTINGS","OWNER_SETUP","OWNER_SESSION","OWNER_LOGIN","OWNER_LOGIN_SESSION","PUSH_FENCE",
                 "WORKFLOW_API","WORKFLOW_IDENTITY","NODE_INVENTORY","READ_NODE_CONTRACT",
                 "NAVIGATION","TRIGGER_VISIBLE","READER_VISIBLE","PAGE_IDENTITY","SCREENSHOT"}
        def stages(raw):
            return [m.decode("ascii") for m in re.findall(rb"(?m)^E17_N8N_UI_PHASE:([A-Z_0-9]+)\r?$",raw)
                    if m.decode("ascii") in allowed or re.fullmatch(rb"OWNER_(?:SETUP|LOGIN)_HTTP_[1-5][0-9]{2}",m)]
        try:
            raw=docker("start","-a",name,timeout=300)
        except Exception:
            # The fixed Docker adapter suppresses stderr. Inspect only fixed
            # markers from stdout, never raw browser logs, credentials or body.
            try: markers=stages(docker("logs",name,timeout=10))
            except Exception: markers=[]
            last=markers[-1] if markers else "PROCESS_START"
            diagnostic={"classification":"V3_E17_N8N_BROWSER_FAILURE",
                        "source_sha":receipt["source_sha"],"run_id":rid,
                        "mode":"capture","phase":last,"production_authorized":False}
            print(json.dumps(diagnostic,sort_keys=True),flush=True)
            raise RuntimeError("native n8n browser unavailable: "+last) from None
        require(0<len(raw)<=6*1024*1024,"bounded canvas envelope")
        markers=stages(raw)
        require(markers and markers[-1]=="SCREENSHOT",
                "native browser phase sequence")
        lines=[line for line in raw.splitlines() if not line.startswith(b"E17_N8N_UI_PHASE:")]
        require(len(lines)==1,"one native browser envelope")
        got=json.loads(lines[0])
        require(got["workflow_id"]==wid and got["run_id"]==rid
                and type(got["blocked_requests"]) is int and got["blocked_requests"]>=0,"foreign canvas")
        png=base64.b64decode(got["png"],validate=True)
        require(24<len(png)<=4*1024*1024 and png[:16]==bytes.fromhex("89504e470d0a1a0a0000000d49484452")
                and struct.unpack(">II",png[16:24])==(1920,1080),"desktop PNG")
        filename="n8n-e17-workflow-1920x1080.png"
        with (root/filename).open("xb") as f:f.write(png)
        return {"classification":"V3_E17_N8N_NATIVE_CANVAS","source_sha":receipt["source_sha"],
                "run_id":rid,"workflow_id":wid,"handoff_sha256":receipt["handoff_sha256"],
                "n8n_image_id":row["Image"],"browser_image_id":browser,"capture":filename,
                "sha256":hashlib.sha256(png).hexdigest(),"width":1920,"height":1080,
                "blocked_requests":got["blocked_requests"],"canvas_only":True,
                "execution_result_visible":False,"additional_execution":False,
                "production_authorized":False,"result":"PASS"}
    finally:
        docker("rm","-f",name,timeout=30)
