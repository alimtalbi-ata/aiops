"""Capture the native Prometheus targets view of the same terminal E17 Run.

Use the existing pinned browser and private collector namespace. No writes,
synthetic screenshot, new target, additional service or incident replay.
"""
import base64
import hashlib
import json
import re
import struct
from named_e17_glpi_projection import require

SCRIPT=r"""import base64,json,re,sys
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright
spec=json.loads(sys.argv[1])
origin="http://127.0.0.1:9090"
host="127.0.0.1:9090"
with sync_playwright() as pw:
    browser=pw.chromium.launch(args=["--no-sandbox"])
    ctx=browser.new_context(viewport={"width":1920,"height":1080},device_scale_factor=1,
                           locale="en-US",timezone_id="UTC",service_workers="block",accept_downloads=False)
    def fence(route):
        req=route.request;u=urlsplit(req.url)
        if (u.scheme,u.netloc)==("http",host) and req.method in ("GET","HEAD"):
            route.continue_()
        else:route.abort()
    ctx.route("**/*",fence)
    def targets():
        response=ctx.request.get(origin+"/api/v1/targets",timeout=10000,max_redirects=0)
        assert response.ok,"native target inventory"
        doc=response.json()
        assert doc["status"]=="success"
        rows=doc["data"]["activeTargets"]
        assert len(rows)==len(spec["jobs"]) and {row["labels"]["job"] for row in rows}==set(spec["jobs"])
        assert all(row["health"]=="up" for row in rows)
        row=next(row for row in rows if row["labels"]["job"]==spec["job"])
        assert row["labels"]["instance"]==spec["target"] and row["labels"]["snapshot_scope"]=="terminal_lab"
        return sorted([{"job":row["labels"]["job"],"instance":row["labels"]["instance"],
                        "health":row["health"]} for row in rows],key=lambda row:row["job"])
    before=targets()
    page=ctx.new_page()
    response=page.goto(origin+"/targets",wait_until="domcontentloaded")
    assert response is not None and response.ok and urlsplit(page.url).netloc==host
    def in_view(locator):
        for candidate in locator.all():
            if not candidate.is_visible():continue
            rect=candidate.bounding_box()
            if rect and rect["y"]>=0 and rect["y"]+rect["height"]<=1080 and rect["x"]>=0 and rect["x"]+rect["width"]<=1920:
                return True
        return False
    # Keep the actual native targets layout. Do not inject a DOM overlay.
    for job in spec["jobs"]:
        page.get_by_text(re.compile(r"^"+re.escape(job)+r"(?:\s|$)")).first.wait_for(state="visible",timeout=30000)
    snapshot=page.get_by_text(spec["target"],exact=False)
    snapshot.first.wait_for(state="visible",timeout=30000)
    snapshot.first.scroll_into_view_if_needed()
    visible_jobs=[job for job in spec["jobs"]
                  if in_view(page.get_by_text(re.compile(r"^"+re.escape(job)+r"(?:\s|$)")))]
    assert spec["job"] in visible_jobs and in_view(snapshot),"snapshot target outside desktop viewport"
    assert targets()==before,"target inventory changed during capture"
    assert urlsplit(page.url).path=="/targets","foreign native page"
    png=page.screenshot(animations="disabled",full_page=False)
    print(json.dumps({"targets":before,"visible_jobs":sorted(visible_jobs),
                      "png":base64.b64encode(png).decode("ascii")}))
    browser.close()
"""

def capture(docker,root,source,prom,browser,images,spec,measured_sha,emit):
    rid=spec["run_id"]
    require(re.fullmatch(r"[a-f0-9]{40}",source) and re.fullmatch(r"RUN-[A-F0-9]{16}",rid)
            and re.fullmatch(r"[a-f0-9]{64}",prom) and re.fullmatch(r"sha256:[a-f0-9]{64}",browser)
            and re.fullmatch(r"[a-f0-9]{64}",measured_sha),"native target capture pins")
    row,=json.loads(docker("inspect","--type","container",prom))
    require(row["State"]["Running"] and row["Image"]==images["prometheus"]["engine_image_id"]
            and not row["HostConfig"]["PortBindings"] and not row["HostConfig"]["Privileged"],"private collector")
    name="v3-e17-prometheus-targets-browser"
    require(not docker("ps","-aq","--filter","name=^/"+name+"$").strip(),"existing browser")
    docker("create","--name",name,"--network","container:"+prom,"--pull","never",
           "--user","1000:1000","--read-only","--cap-drop","ALL","--security-opt","no-new-privileges:true",
           "--shm-size","256m","--tmpfs","/tmp:rw,nosuid,nodev,size=512m,mode=1777","-e","HOME=/tmp",
           "--entrypoint","python",browser,"-B","-c",SCRIPT,json.dumps(spec))
    try:
        row,=json.loads(docker("inspect","--type","container",name))
        require(row["Image"]==browser and row["HostConfig"]["NetworkMode"]=="container:"+prom
                and row["HostConfig"]["ReadonlyRootfs"] and not row["HostConfig"]["Privileged"]
                and not any(m["Type"]=="bind" for m in row["Mounts"]),"native browser scope")
        raw=docker("start","-a",name,timeout=240)
        require(0<len(raw)<=6*1024*1024,"bounded screenshot envelope")
        got=json.loads(raw)
        targets=got["targets"];visible=got["visible_jobs"]
        require(type(targets) is list and len(targets)==len(spec["jobs"])
                and {x["job"] for x in targets}==set(spec["jobs"])
                and all(set(x)=={"job","instance","health"} and x["health"]=="up" for x in targets)
                and any(x["job"]==spec["job"] and x["instance"]==spec["target"] for x in targets)
                and type(visible) is list and visible==sorted(set(visible))
                and spec["job"] in visible and set(visible)<=set(spec["jobs"]),"foreign target inventory")
        png=base64.b64decode(got["png"],validate=True)
        require(24<len(png)<=4*1024*1024 and png[:16]==bytes.fromhex("89504e470d0a1a0a0000000d49484452")
                and struct.unpack(">II",png[16:24])==(1920,1080),"desktop PNG")
        filename="prometheus-e17-targets-1920x1080.png"
        with (root/filename).open("xb") as f:f.write(png)
        emit("named-e17-prometheus-capture.json",{
            "classification":"V3_E17_NATIVE_PROMETHEUS_TARGETS_CAPTURE","source_sha":source,
            "run_id":rid,"metrics_sha256":measured_sha,"target_inventory":targets,
            "visible_jobs":visible,"snapshot_job":spec["job"],"snapshot_target":spec["target"],
            "prometheus_image_id":images["prometheus"]["engine_image_id"],"browser_image_id":browser,
            "capture":filename,"sha256":hashlib.sha256(png).hexdigest(),"width":1920,"height":1080,
            "native_targets_page":True,"production_authorized":False,"result":"PASS"})
    finally:
        docker("rm","-f",name,timeout=30)
