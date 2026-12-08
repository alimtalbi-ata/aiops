"""Capture the signed Grafana dashboard after real installed intake, without metric injection."""
import base64, json, os, re, subprocess
from oci_transport import require, digest

UID="aiops-v3-lab"
METRICS={"aiops_runs_total","aiops_runs_running","aiops_runs_blocked","aiops_runs_resolved"}

def query_allowlist(contract):
    require(set(range(1,8))<=set(map(int,contract)),"dashboard inventory")
    return sorted({q["expr"] for panel in contract.values() for q in panel["targets"].values()})

def verify_delta(proof):
    before,after=proof["sql_before"],proof["sql_after"]
    require(proof["classification"]=="V3_FULL_ENTERPRISE_INSTALLED_INTAKE_METRIC_READBACK_ONLY"
            and proof["result"]=="PASS" and proof["aggregation_only"] is True
            and proof["action_authorized"] is False and proof["production_authorized"] is False
            and set(before)==set(after)==set(proof["metrics"])==METRICS,"metric proof scope")
    for k in METRICS:
        require(type(before[k]) is int and before[k]>=0 and type(after[k]) is int
                and after[k]==before[k]+(1 if k=="aiops_runs_total" else 0)
                and proof["metrics"][k]=={"prometheus":after[k],"grafana":after[k]},"metric delta")
    require(re.fullmatch(r"RUN-[A-F0-9]{16}",proof["run_id"]) is not None
            and proof["incident_id"]=="INC-N8N-LAB-VCENTER_API_DOWN-INSTALLED1","incident scope")

BROWSER_CODE=r"""
import base64,json,sys
from pathlib import Path
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright
p=json.loads(sys.stdin.buffer.read(65537))
assert Path("/lab/source-sha").read_text().strip()==p["source_sha"]
origin="http://grafana:3000"
allowed=set(p["expressions"])
counts={"queries":0,"blocked":0,"login":0,"query_success":0,"query_failure":0}
phase="login"
with sync_playwright() as pw:
    browser=pw.chromium.launch(headless=True)
    try:
        ctx=browser.new_context(viewport={"width":1920,"height":1080},device_scale_factor=1,
                                locale="en-US",timezone_id="UTC",service_workers="block",accept_downloads=False)
        def fence(route):
            r=route.request;u=urlsplit(r.url)
            local=(u.scheme,u.hostname,u.port)==("http","grafana",3000)
            ok=local and r.method in ("GET","HEAD")
            if local and r.method=="POST":
                if phase=="login" and u.path=="/login" and counts["login"]==0:
                    counts["login"]+=1;ok=True
                elif phase=="read" and u.path=="/api/ds/query":
                    try:
                        body=r.post_data_json; qs=body["queries"]
                        ok=0<len(qs)<=30 and all(q["expr"] in allowed and
                            q["datasource"]["uid"]=="v3-lab-prometheus" and
                            q["datasource"]["type"]=="prometheus" for q in qs)
                        if ok: counts["queries"]+=1
                    except Exception: ok=False
            if ok: route.continue_()
            else: counts["blocked"]+=1;route.abort()
        ctx.route("**/*",fence)
        ctx.route_web_socket("**/*",lambda ws:ws.close())
        page=ctx.new_page()
        def response(r):
            u=urlsplit(r.url)
            if u.hostname=="grafana" and u.path=="/api/ds/query":
                counts["query_success" if r.ok else "query_failure"]+=1
        page.on("response",response)
        page.goto(origin+"/login",wait_until="domcontentloaded",timeout=30000)
        page.locator('input[name="user"]').fill("admin")
        page.locator('input[name="password"]').fill(p["password"])
        page.get_by_role("button",name="Log in",exact=True).click()
        page.wait_for_url(lambda u: urlsplit(u).hostname=="grafana" and urlsplit(u).path!="/login",timeout=30000)
        phase="read"
        resp=page.goto(origin+"/d/aiops-v3-lab?orgId=1&from=now-15m&to=now&kiosk",wait_until="domcontentloaded",timeout=30000)
        assert resp is not None and resp.ok and urlsplit(page.url).hostname=="grafana"
        for title in ("Runs Total","Runs Running","Blocked Runs","Resolved Runs","Run lifecycle"):
            page.wait_for_function("s=>document.body.innerText.includes(s)",arg=title,timeout=30000)
        page.wait_for_function("()=>!document.body.innerText.includes('Loading dashboard')",timeout=30000)
        # Wait for actual signed PromQL queries, not a static dashboard shell.
        for _ in range(60):
            if counts["query_success"]>=1 and counts["query_failure"]==0: break
            page.wait_for_timeout(500)
        assert counts["query_success"]>=1 and counts["query_failure"]==0
        png=page.screenshot(animations="disabled")
    finally: browser.close()
print(json.dumps({"png":base64.b64encode(png).decode(),**counts}))
"""

def capture(proof,contract,images,env,output):
    verify_delta(proof)
    require(os.getenv("GITHUB_ACTIONS")=="true" and os.getenv("RUNNER_ENVIRONMENT")=="github-hosted"
            and os.getuid()!=0 and os.getenv("DOCKER_HOST")==f"unix:///run/user/{os.getuid()}/docker.sock","LAB only")
    def docker(*a):
        return subprocess.check_output(["docker",*a],stderr=subprocess.PIPE,timeout=30)
    daemon=proof["receiver_daemon"]
    require(docker("info","--format","{{.ID}}").decode().strip()==daemon
            and b"name=rootless" in docker("info","--format","{{json .SecurityOptions}}")
            and docker("info","--format","{{.DockerRootDir}}").decode().strip()=="/tmp/aiops-v3-rootless-ci/docker-data","foreign daemon")
    image=images["enterprise-browser"]
    row,=json.loads(docker("image","inspect",image["reference"]))
    require(row["Id"]==image["engine_image_id"] and image["reference"] in row["RepoDigests"],"foreign browser")
    net="v3-full-technical-ci_observability"
    require(docker("network","inspect","--format","{{.Internal}}",net).strip()==b"true","private observability network")
    ids=json.loads((output/"containers.json").read_bytes())
    graf,=json.loads(docker("inspect",ids["grafana"]["container_id"]))
    require(graf["Image"]==images["grafana"]["engine_image_id"] and graf["State"]["Running"] is True
            and net in graf["NetworkSettings"]["Networks"],"foreign Grafana")
    pins={"source_sha":proof["source_sha"],"expressions":query_allowlist(contract),"password":env["V3_GRAFANA_PASSWORD"]}
    cmd=["docker","run","--rm","-i","--network",net,"--pull","never","--user","1000:1000","--read-only",
         "--cap-drop","ALL","--security-opt","no-new-privileges","--tmpfs","/tmp:rw,nosuid,nodev,size=512m,mode=1777",
         "--shm-size","256m","-e","HOME=/tmp","--entrypoint","python",image["reference"],"-B","-c",BROWSER_CODE]
    try:
        raw=subprocess.check_output(cmd,input=json.dumps(pins).encode(),stderr=subprocess.PIPE,timeout=180)
    except (subprocess.CalledProcessError,subprocess.TimeoutExpired):
        raise RuntimeError("native Grafana capture failed") from None
    require(0<len(raw)<=8*1024*1024,"capture response bound")
    data=json.loads(raw)
    png=base64.b64decode(data["png"],validate=True)
    require(png[:8]==bytes.fromhex("89504e470d0a1a0a") and png[12:16]==b"IHDR"
            and int.from_bytes(png[16:20],"big")==1920 and int.from_bytes(png[20:24],"big")==1080
            and data["login"]==1 and data["queries"]>=1 and data["query_success"]>=1 and data["query_failure"]==0,"capture fence")
    with (output/"grafana-installed-intake.png").open("xb") as f: f.write(png)
    return {"classification":"V3_FULL_ENTERPRISE_NATIVE_GRAFANA_CAPTURE_ONLY","result":"PASS",
            **{k:proof[k] for k in ("source_sha","receiver_daemon","bom_sha256","archive_sha256","run_id","incident_id")},
            "observability_receipt_sha256":digest((output/"n8n-installed-observability.json").read_bytes()),
            "capture_sha256":digest(png),"dashboard_uid":UID,"dashboard_panels":len(contract),
            "signed_queries":sum(len(x["targets"]) for x in contract.values()),
            "browser_query_requests":data["queries"],"browser_query_success":data["query_success"],
            "blocked_requests":data["blocked"],"viewport":[1920,1080],"aggregate_metrics_only":True,
            "production_authorized":False}
