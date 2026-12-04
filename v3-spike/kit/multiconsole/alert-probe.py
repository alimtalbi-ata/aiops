"""Read actual rule and Alertmanager group state; no synthetic alert API writes."""
import hashlib
import json
import os
from pathlib import Path
import sys
import time
from urllib.parse import urlsplit
from urllib.request import build_opener, ProxyHandler, HTTPRedirectHandler

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None

def require(ok,msg):
    if not ok:
        raise RuntimeError(msg)

def endpoint(origin):
    u=urlsplit(origin)
    require(u.scheme=="http" and u.hostname=="127.0.0.1" and
            u.port and u.port not in (7770,7777,7790) and origin==f"http://127.0.0.1:{u.port}","loopback")
    return origin

def get(origin,path):
    with build_opener(ProxyHandler({}),NoRedirect()).open(origin+path,timeout=5) as r:
        raw=r.read(1048577)
        require(r.status==200 and len(raw)<=1048576,"bounded API")
        return json.loads(raw)

def read(prom,am,phase):
    series=get(prom,"/api/v1/query?query=up%7Bjob%3D%22v3-worker%22%7D")["data"]["result"]
    groups=get(am,"/api/v2/alerts/groups")
    active=[(g["receiver"]["name"],x) for g in groups for x in g["alerts"]
            if x["labels"].get("alertname")=="V3WorkerScrapeUnavailable"]
    require(len(series)==1,"one actual worker target")
    require(series[0]["metric"]["job"]=="v3-worker","worker identity")
    up=float(series[0]["value"][1])
    if phase=="firing":
        require(up==0 and len(active)==1,"actual unavailable target and active alert")
        receiver,alert=active[0]
        require(receiver=="v3-lab-observe-only" and alert["labels"].get("lab")=="synthetic"
                and alert["labels"].get("job")=="v3-worker" and alert["status"]["state"]=="active","route")
        return {"up":up,"receiver":receiver,"fingerprint":alert["fingerprint"],"labels":alert["labels"]}
    require(up==1 and not active,"healthy target and no alert")
    return {"up":up,"active_alerts":0}

def main():
    require(os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted"
            and os.getuid()!=0,"CI only")
    prom,am,phase,out=sys.argv[1:]
    prom,am=endpoint(prom),endpoint(am)
    require(phase in ("baseline","firing","recovered"),"phase")
    for i in range(60):
        try:
            row=read(prom,am,phase)
            break
        except Exception:
            if i==59:
                raise
            time.sleep(2)
    row.update(classification="V3_REAL_SCRAPE_ALERT_READBACK",phase=phase,result="PASS",
               source_sha=os.environ["GITHUB_SHA"],production_authorized=False,
               incident_ingestion_qualified=False,notification_delivery_qualified=False)
    p=Path(out)
    p.write_text(json.dumps(row,sort_keys=True,indent=2)+"\n")
    print(json.dumps(row,sort_keys=True))
    if phase=="firing":
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            b=pw.chromium.launch(headless=True)
            try:
                ctx=b.new_context(viewport={"width":1920,"height":1080},locale="en-US",timezone_id="UTC",
                                  service_workers="block",accept_downloads=False)
                def fence(route):
                    u=urlsplit(route.request.url)
                    if u.scheme=="http" and u.netloc==urlsplit(am).netloc and route.request.method in ("GET","HEAD"):
                        route.continue_()
                    else:
                        route.abort()
                ctx.route("**/*",fence)
                ctx.route_web_socket("**/*",lambda ws:ws.close())
                page=ctx.new_page()
                page.goto(am+"/#/alerts",wait_until="domcontentloaded")
                page.wait_for_function("() => document.body.innerText.includes('V3WorkerScrapeUnavailable')",timeout=30000)
                png=page.screenshot(animations="disabled")
                require(png.startswith(b"\x89PNG\r\n\x1a\n"),"PNG")
                (p.parent/"alertmanager-active.png").write_bytes(png)
                row["capture_sha256"]=hashlib.sha256(png).hexdigest()
                row["viewport"]=[1920,1080]
                p.write_text(json.dumps(row,sort_keys=True,indent=2)+"\n")
            finally:
                b.close()

if __name__=="__main__":
    main()
