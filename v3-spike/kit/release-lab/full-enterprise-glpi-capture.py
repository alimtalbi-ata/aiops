"""Native same-runtime GLPI capture on the signed Enterprise browser appliance."""
import base64, hashlib, json, os, re, subprocess
from pathlib import Path
from oci_transport import require, digest

BROWSER_CODE=r"""
import base64,json,re,sys
from pathlib import Path
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright
p=json.loads(sys.stdin.buffer.read(8193))
assert Path("/lab/source-sha").read_text().strip()==p["source_sha"]
assert re.fullmatch(r"RUN-[A-F0-9]{16}",p["run_id"])
assert p["incident_id"]=="INC-N8N-LAB-VCENTER_API_DOWN-INSTALLED1"
assert type(p["ticket_id"]) is int and p["ticket_id"]>0
origin="http://glpi"
host="glpi"
phase="login"
blocked=0
login_posts=0
with sync_playwright() as pw:
    browser=pw.chromium.launch(headless=True)
    try:
        ctx=browser.new_context(viewport={"width":1920,"height":1080},device_scale_factor=1,
                               locale="en-US",timezone_id="UTC",service_workers="block",accept_downloads=False)
        def fence(route):
            global blocked,login_posts
            q=route.request
            u=urlsplit(q.url)
            local=u.scheme=="http" and u.hostname==host and u.port in (None,80) and not u.username
            login=(phase=="login" and q.method=="POST" and u.path in ("/front/login.php","/index.php","/"))
            if local and (q.method in ("GET","HEAD") or (login and login_posts==0)):
                if login: login_posts+=1
                route.continue_()
            else:
                blocked+=1
                route.abort()
        ctx.route("**/*",fence)
        ctx.route_web_socket("**/*",lambda ws:ws.close())
        page=ctx.new_page()
        page.goto(origin+"/",wait_until="domcontentloaded",timeout=30000)
        # Default administrator exists only in this newly installed disposable GLPI LAB.
        form=page.locator("form").filter(has=page.locator('input[type="password"]:visible')).first
        form.locator('input[type="text"]:visible,input[autocomplete="username"]:visible').first.fill("glpi")
        form.locator('input[type="password"]:visible').first.fill("glpi")
        form.locator('button[type="submit"],input[type="submit"]').first.click()
        page.wait_for_url(lambda u: urlsplit(u).hostname==host and ("/front/central.php" in u or "/front/helpdesk.public.php" in u),timeout=30000)
        phase="read"
        path="/front/ticket.form.php?id="+str(p["ticket_id"])
        resp=page.goto(origin+path,wait_until="domcontentloaded",timeout=30000)
        assert resp is not None and resp.ok and urlsplit(page.url).hostname==host
        assert urlsplit(page.url).path=="/front/ticket.form.php" and urlsplit(page.url).query=="id="+str(p["ticket_id"])
        for value in (p["run_id"],p["incident_id"],"Core status: CREATED","Root cause: UNKNOWN","Operational decision: DENY"):
            page.wait_for_function("value => document.body.innerText.includes(value)",arg=value,timeout=30000)
        png=page.screenshot(animations="disabled")
    finally:
        browser.close()
print(json.dumps({"png":base64.b64encode(png).decode(),"blocked":blocked,"login_posts":login_posts,"read_phase_writes_forwarded":0}))
"""

def decode_capture(raw):
    require(0<len(raw)<=8*1024*1024,"capture response bound")
    data=json.loads(raw)
    require(set(data)=={"png","blocked","login_posts","read_phase_writes_forwarded"}
            and type(data["blocked"]) is int and data["blocked"]>=0
            and data["login_posts"]==1 and data["read_phase_writes_forwarded"]==0,"capture fence")
    png=base64.b64decode(data["png"],validate=True)
    require(len(png)>24 and png[:8]==bytes.fromhex("89504e470d0a1a0a")
            and png[12:16]==b"IHDR" and int.from_bytes(png[16:20],"big")==1920
            and int.from_bytes(png[20:24],"big")==1080,"capture dimensions")
    return png,data

def capture(ticket,glpi_identity,browser_identity,client,output):
    require(os.getenv("GITHUB_ACTIONS")=="true" and os.getenv("RUNNER_ENVIRONMENT")=="github-hosted"
            and os.getuid()!=0 and os.getenv("DOCKER_HOST")==f"unix:///run/user/{os.getuid()}/docker.sock","LAB only")
    require(ticket["classification"]=="V3_FULL_ENTERPRISE_NATIVE_GLPI_INTAKE_PROJECTION_ONLY"
            and ticket["result"]=="PASS" and ticket["native_rest_created"] is True
            and ticket["native_rest_readback"] is True and ticket["action_authorized"] is False
            and ticket["production_authorized"] is False,"native ticket receipt")
    def docker(*a):
        return subprocess.check_output(["docker",*a],stderr=subprocess.PIPE,timeout=30)
    require(docker("info","--format","{{.ID}}").decode().strip()==ticket["receiver_daemon"]
            and b"name=rootless" in docker("info","--format","{{json .SecurityOptions}}")
            and docker("info","--format","{{.DockerRootDir}}").decode().strip()=="/tmp/aiops-v3-rootless-ci/docker-data","foreign daemon")
    image,=json.loads(docker("image","inspect",browser_identity["reference"]))
    require(image["Id"]==browser_identity["engine_image_id"] and browser_identity["reference"] in image["RepoDigests"],"foreign browser")
    service,=json.loads(docker("inspect",glpi_identity["container_id"]))
    net="v3-full-glpi-ci_edge"
    require(service["Image"]==glpi_identity["image_id"] and service["State"]["Running"] is True
            and net in service["NetworkSettings"]["Networks"],"foreign GLPI")
    def native_hash():
        data=client.read_ticket(ticket["ticket_id"])
        return hashlib.sha256(json.dumps(data,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    require(native_hash()==ticket["native_ticket_sha256"],"native pre-capture readback")
    pins={k:ticket[k] for k in ("source_sha","run_id","incident_id","ticket_id")}
    cmd=["docker","run","--rm","-i","--network",net,"--pull","never","--user","1000:1000","--read-only",
         "--cap-drop","ALL","--security-opt","no-new-privileges","--tmpfs","/tmp:rw,nosuid,nodev,size=512m,mode=1777",
         "--shm-size","256m","-e","HOME=/tmp","--entrypoint","python",browser_identity["reference"],"-B","-c",BROWSER_CODE]
    try:
        raw=subprocess.check_output(cmd,input=json.dumps(pins).encode(),stderr=subprocess.PIPE,timeout=150)
    except (subprocess.CalledProcessError,subprocess.TimeoutExpired):
        raise RuntimeError("native GLPI browser capture failed") from None
    png,data=decode_capture(raw)
    require(native_hash()==ticket["native_ticket_sha256"],"native post-capture readback")
    require(docker("info","--format","{{.ID}}").decode().strip()==ticket["receiver_daemon"],"daemon changed")
    path=output/"glpi-installed-ticket.png"
    with path.open("xb") as f: f.write(png)
    return {"classification":"V3_FULL_ENTERPRISE_NATIVE_GLPI_CAPTURE_ONLY","result":"PASS",
            **pins,"receiver_daemon":ticket["receiver_daemon"],"bom_sha256":ticket["bom_sha256"],
            "archive_sha256":ticket["archive_sha256"],"native_ticket_sha256":ticket["native_ticket_sha256"],
            "capture_sha256":digest(png),"browser_image":browser_identity["reference"],
            "viewport":[1920,1080],"read_phase_writes_forwarded":0,"blocked_requests":data["blocked"],
            "canonical_readback_unchanged":True,"production_authorized":False}
