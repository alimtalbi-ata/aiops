"""Read back every NOC target through Grafana on the isolated GitHub LAB."""
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import time
from urllib.parse import urlencode
from urllib.request import urlopen

BASE = "http://127.0.0.1:13000"
SHOP = "novashop-prom"
CORE = "v3-lab-prometheus"
OUT = Path("shots")


def traffic():
    for step in range(2500):
        try:
            with urlopen("http://127.0.0.1:8080/api/catalog",timeout=3) as r:
                r.read()
        except OSError:
            pass
        time.sleep((0.08,0.2,0.12,0.35)[(step//65)%4])


def error():
    from novashop_redis_campaign import preflight
    preflight()
    tasks=subprocess.check_output(["docker","ps","-q","--filter","label=com.docker.swarm.service.name=novashop_api"],text=True).split()
    if len(tasks)!=2:
        raise RuntimeError("expected two disposable API replicas")
    # Only the existing local LAB control of a single, automatically expiring fixture.
    subprocess.run(["docker","exec",tasks[0],"python","-c", """
from urllib.request import Request,urlopen
import json
r=urlopen(Request("http://127.0.0.1:8000/internal/fault",data=b'{"mode":"error","ttl_seconds":15}',headers={"Content-Type":"application/json"}),timeout=4)
assert json.load(r)["mode"]=="error"
"""],check=True)


def get(path):
    with urlopen(BASE+path,timeout=18) as r:
        return json.load(r)


def series(ds,expr,start,end):
    query=urlencode(dict(query=expr,start=start,end=end,step=3))
    answer=get("/api/datasources/proxy/uid/"+ds+"/api/v1/query_range?"+query)
    assert answer["status"]=="success"
    rows=answer["data"]["result"]
    return [float(v) for row in rows for _,v in row["values"] if math.isfinite(float(v))]


def verify():
    from playwright.sync_api import sync_playwright
    start=int((OUT/"start").read_text())
    end=int(time.time())
    source=Path(os.environ["RUNNER_TEMP"])/"novashop"
    runs=json.loads((source/"twin-readback.json").read_text())
    assert runs["production_authorized"] is False and runs["action_authorized"] is False
    report=dict(sha=os.environ["GITHUB_SHA"],production_authorized=False,start=start,end=end,
                cases=[dict(run=c["run"]["run_id"],scenario=c["observation"]["scenario_id"]) for c in runs["cases"]],boards={})
    assert len(set(c["run"] for c in report["cases"]))==3
    errors=[]
    for uid,ds,number in [("gamma-shop-noc",SHOP,22),("gamma-core-noc",CORE,16)]:
        path=Path("v3-spike/vertical/noc")/(uid+".json")
        dashboard=json.loads(path.read_text())
        remote=get("/api/dashboards/uid/"+uid)["dashboard"]
        assert len(remote["panels"])==number
        results=report["boards"][uid]=dict(sha256=hashlib.sha256(path.read_bytes()).hexdigest(),panels={})
        for panel in remote["panels"]:
            assert panel["datasource"]["uid"]==ds
            original=next(p for p in dashboard["panels"] if p["id"]==panel["id"])
            assert [t["expr"] for t in original["targets"]]==[t["expr"] for t in panel["targets"]]
            stats=[]
            for t in panel["targets"]:
                values=series(ds,t["expr"],start,end)
                if not values:
                    errors.append([uid,panel["id"],t["refId"]])
                stats.append(dict(ref=t["refId"],samples=len(values),low=min(values,default=None),high=max(values,default=None)))
            results["panels"][panel["id"]]=stats
            print(uid,panel["id"],stats,flush=True)
    signals={"S3":(SHOP,'min(shop_dependency_up{dependency="s3"})'),
             "Redis":(SHOP,'min(shop_dependency_up{dependency="redis"})'),
             "API":(SHOP,'max(shop_fault_active{mode="error"})'),
             "Media":(SHOP,'max(probe_http_status_code{job="media-probe"})'),
             "Runs":(CORE,'aiops_runs_total{job="v3-core"}'),
             "Evidence":(CORE,'aiops_evidence_total{job="v3-evidence"}'),
             "Services":(CORE,'sum(up{job=~"v3-(core|policy|twin|evidence|worker)"})')}
    traces=report["traces"]={k:series(ds,expr,start,end) for k,(ds,expr) in signals.items()}
    for k,v in traces.items():
        print(k,v,flush=True)
    report["missing"]=errors
    (OUT/"metrics.json").write_text(json.dumps(report,indent=2))
    with sync_playwright() as pw:
        with pw.chromium.launch() as browser:
            p=browser.new_page(viewport={"width":1920,"height":1080})
            for uid in report["boards"]:
                p.goto(f"{BASE}/d/{uid}/noc?from={start*1000}&to={end*1000}&theme=dark&kiosk")
                p.wait_for_timeout(5000)
                for i in range(3 if uid=="gamma-shop-noc" else 2):
                    if i:
                        p.mouse.move(1100,750)
                        p.mouse.wheel(0,840)
                        p.wait_for_timeout(2500)
                    print(uid,i,p.locator("body").inner_text()[:350])
                    p.screenshot(path=str(OUT/f"{uid}-{i}.png"))
    assert not errors,errors
    for name in ("Redis","S3"):
        assert traces[name][0]==traces[name][-1]==1 and 0 in traces[name],name
    assert 1 in traces["API"] and traces["API"][-1]==0
    assert 503 in traces["Media"] and traces["Media"][-1]==200
    assert traces["Runs"][-1]-traces["Runs"][0]==3
    assert traces["Evidence"][-1]>traces["Evidence"][0] and traces["Services"][-1]==5
    print("GAMMA_NOC_PROMETHEUS_PASS",flush=True)


if __name__=="__main__":
    if os.environ.get("RUNNER_ENVIRONMENT")!="github-hosted" or os.environ.get("GITHUB_REF")!="refs/heads/lab/gamma-noc-bf740121":
        raise RuntimeError("disposable CI required")
    {"traffic":traffic,"error":error,"verify":verify}[sys.argv[1]]()
