"""Read the native signed Grafana dashboard after the retained diagnosis.

Only the existing receiver's verified container, same LAB counts and browser
image. No dashboard editing, new ingestion or replay.
"""
import base64,hashlib,json,re,struct,subprocess
from oci_transport import require
from importlib import import_module
from inspect import getsource

retained=import_module("full-enterprise-retained-dossier")


def history_plan(dashboard):
    """Use only the admitted dashboard. Keep the legacy four-panel contract."""
    ids = {7, 8, 9, 10}
    if dashboard is None:
        return {str(i): None for i in ids}
    require(dashboard["uid"] == "aiops-v3-lab", "foreign dashboard")
    panels = dashboard["panels"]
    if len(panels) == 16:
        ids.update({13, 14, 15, 16})
    else:
        require(len(panels) == 12, "unknown dashboard layout")
    plan = {}
    for panel in panels:
        if panel["type"] != "timeseries":
            continue
        key = str(panel["id"])
        refs = {t["refId"]: t["expr"] for t in panel["targets"]}
        expected = set("ABCD") if key in ("8", "9") else {"A"}
        require(key not in plan and len(refs) == len(panel["targets"]) and
                set(refs) == expected and all(refs.values()), "invalid sealed targets")
        plan[key] = refs
    require(set(plan) == {str(i) for i in ids}, "invalid sealed panel inventory")
    return plan


def read_history(document, plan, request, origin, start, end, phase):
    """Sent unchanged to the browser. Do not rely on receiver imports here."""
    phase("HISTORY_INVENTORY")
    panels = [p for p in document["dashboard"]["panels"] if p["type"] == "timeseries"]
    assert len(panels) == len(plan), "historical panel count"
    history = {}
    for panel in panels:
        phase("HISTORY_INVENTORY")
        key = str(panel["id"])
        assert key in plan and key not in history, "historical panel identity"
        targets = panel["targets"]
        refs = {t["refId"]: t["expr"] for t in targets}
        assert refs and len(refs) == len(targets), "duplicate or missing targets"
        assert plan[key] is None or refs == plan[key], "foreign historical targets"
        checks = []
        for target in targets:
            phase("HISTORY_QUERY")
            response = request.get(origin + "/api/datasources/proxy/uid/v3-lab-prometheus/api/v1/query_range",
                                   params={"query": target["expr"], "start": start, "end": end, "step": 10})
            assert response.ok, "native range query"
            doc = response.json()
            assert doc["status"] == "success" and doc["data"]["resultType"] == "matrix"
            phase("HISTORY_POINTS")
            rows = doc["data"]["result"]
            assert rows and all(len(row["values"]) >= 2 for row in rows), "empty native history"
            checks.append({"refId": target["refId"], "series": len(rows),
                           "minimum_points": min(len(row["values"]) for row in rows)})
        history[key] = checks
    assert set(history) == set(plan), "historical panel inventory"
    return history


def capture(grafana_cid,images,env,out,rid,expected,*,source_sha=None,history_start=None,dashboard=None):
    """Reuse the native dashboard journey for a same-source named LAB.

    Legacy signed receiver retains its existing browser reference. A named
    E17 caller must supply the actual source SHA and a locally built browser
    image whose revision label and engine ID match that SHA.
    """
    source=retained.SOURCE if source_sha is None else source_sha
    require(type(source) is str and re.fullmatch(r"[a-f0-9]{40}",source),"source identity")
    browser=images["enterprise-browser"]
    browser_ref=browser["reference"]
    browser_id=browser["engine_image_id"]
    require(re.fullmatch(r"sha256:[a-f0-9]{64}",browser_id),"browser engine identity")
    if source_sha is not None:
        require(browser_ref==browser_id,"named browser must use immutable local engine ID")
        pinned=retained.inspect("image",browser_ref)
        require(pinned["Id"]==browser_id
                and pinned["Config"]["Labels"]["org.opencontainers.image.revision"]==source,
                "named browser source identity")
    require(re.fullmatch(r"[a-f0-9]{12,64}",grafana_cid)
            and re.fullmatch(r"RUN-[A-F0-9]{16}",rid),"exact capture identity")
    require(set(expected)=={"aiops_runs_total","aiops_twin_nodes","aiops_evidence_total"}
            and all(type(v) is int and v>=0 for v in expected.values()),"SQL metric counts")
    grafana=retained.inspect("container",grafana_cid)
    require(grafana["State"]["Running"] and grafana["Image"]==images["grafana"]["engine_image_id"],
            "foreign Grafana")
    plan=history_plan(dashboard)
    script=getsource(read_history)+r"""import base64,json,os,re,sys,time
from urllib.parse import urlsplit,urlencode
from playwright.sync_api import sync_playwright
counts=json.loads(sys.argv[1])
history_start=json.loads(sys.argv[2])
plan=json.loads(sys.argv[3])
origin="http://127.0.0.1:3000"
password=os.environ["V3_GRAFANA_PASSWORD"]
jobs={"aiops_runs_total":"v3-core","aiops_twin_nodes":"v3-twin","aiops_evidence_total":"v3-evidence"}
def phase(name):
    print("GRAFANA_PHASE:"+name,file=sys.stderr,flush=True)
phase("PLAYWRIGHT")
with sync_playwright() as p:
    browser=p.chromium.launch(args=["--no-sandbox"])
    context=browser.new_context(viewport={"width":1920,"height":1080},device_scale_factor=1,
                                locale="en-US",timezone_id="UTC",service_workers="block")
    def fence(route):
        req=route.request
        u=urlsplit(req.url)
        if (u.scheme,u.netloc)==("http","127.0.0.1:3000") and (
                req.method in ("GET","HEAD") or (req.method=="POST" and u.path in ("/login","/api/ds/query"))):
            route.continue_()
        else:
            route.abort()
    context.route("**/*",fence)
    page=context.new_page()
    phase("HEALTH")
    for i in range(45):
        try:
            h=context.request.get(origin+"/api/health",timeout=3000)
            if h.ok and h.json().get("database")=="ok":break
        except Exception:
            pass
        time.sleep(2)
    else: raise RuntimeError("Grafana health not ready")
    phase("LOGIN")
    # Native login uses the existing LAB account; no password in URL or output.
    # Reuse the native browser login journey from history-grafana.py.
    page.goto(origin+"/login",wait_until="domcontentloaded")
    page.locator('input[name="user"]').fill("admin")
    page.locator('input[name="password"]').fill(password)
    page.get_by_role("button",name=re.compile("log in|sign in",re.I)).click()
    page.wait_for_url(lambda url: urlsplit(url).netloc=="127.0.0.1:3000"
                      and urlsplit(url).path!="/login",timeout=30000)
    phase("DASHBOARD_API")
    d=context.request.get(origin+"/api/dashboards/uid/aiops-v3-lab")
    assert d.ok and d.json()["dashboard"]["uid"]=="aiops-v3-lab"
    document=d.json()
    canonical=document["meta"]["url"]
    assert re.fullmatch(r"/d/aiops-v3-lab(?:/[A-Za-z0-9_-]+)?",canonical),"canonical dashboard path"
    required_titles=("Runs Total","Twin Nodes","Evidence","Run lifecycle — historical counts")
    actual_titles=[panel["title"] for panel in document["dashboard"]["panels"]]
    assert all(actual_titles.count(title)==1 for title in required_titles),"dashboard panel inventory"
    phase("DATASOURCE_PROXY")
    metrics={}
    for i in range(24):
        metrics={}
        for name,value in counts.items():
            r=context.request.get(origin+"/api/datasources/proxy/uid/v3-lab-prometheus/api/v1/query",
                params={"query":name+'{job="'+jobs[name]+'"}'})
            if not r.ok:break
            rows=r.json()["data"]["result"]
            if len(rows)!=1 or float(rows[0]["value"][1])!=value:break
            metrics[name]=float(rows[0]["value"][1])
        if set(metrics)==set(counts):break
        time.sleep(2)
    assert set(metrics)==set(counts),"Grafana proxy does not reflect SQL counts"
    history={}
    window="orgId=1&from=now-15m&to=now"
    if history_start is not None:
        phase("HISTORY_RANGE")
        end=int(time.time())
        assert 10<=end-history_start<=1800,"bounded live interval"
        history=read_history(document,plan,context.request,origin,history_start,end,phase)
        window=urlencode({"orgId":1,"from":history_start*1000,"to":end*1000})
    phase("NAVIGATION")
    # Use the API-returned canonical URL. Avoid kiosk mode until the normal
    # native dashboard is visibly qualified; do not inject or alter the DOM.
    response=page.goto(origin+canonical+"?"+window,wait_until="domcontentloaded")
    phase("PAGE_IDENTITY")
    assert response is not None and response.ok,"dashboard navigation response"
    page.wait_for_url(lambda url:urlsplit(url).netloc=="127.0.0.1:3000"
                      and urlsplit(url).path==canonical,timeout=30000)
    for title,marker in zip(required_titles,("TITLE_RUNS","TITLE_TWIN","TITLE_EVIDENCE","TITLE_LIFECYCLE")):
        phase(marker)
        page.get_by_text(title,exact=True).first.wait_for(state="visible",timeout=30000)
    # Wait until all three stat values are present in the native panels.
    for title,name in (("Runs Total","aiops_runs_total"),("Twin Nodes","aiops_twin_nodes"),("Evidence","aiops_evidence_total")):
        phase("STAT_"+name.upper())
        panel=page.get_by_text(title,exact=True).first.locator("xpath=ancestor::*[@data-panelid][1]")
        if panel.count()!=1:
            panel=page.get_by_text(title,exact=True).first.locator("xpath=ancestor::*[@data-testid and contains(@data-testid,'Panel')][last()]")
        if panel.count()==1:
            panel.get_by_text(str(counts[name]),exact=True).first.wait_for(state="visible",timeout=30000)
        else:
            raise AssertionError("stat panel locator unavailable")
    if history_start is not None:
        phase("HISTORY_DOM")
        for panel in document["dashboard"]["panels"]:
            if panel["type"]!="timeseries":continue
            title=page.get_by_text(panel["title"],exact=True).first
            title.scroll_into_view_if_needed(timeout=30000)
            title.wait_for(state="visible",timeout=30000)
        page.get_by_text("No data",exact=True).first.wait_for(state="hidden",timeout=30000)
        page.evaluate("window.scrollTo(0,0)")
    phase("SCREENSHOT")
    raw=page.screenshot(full_page=False)
    browser.close()
    print(json.dumps({"metrics":metrics,"png":base64.b64encode(raw).decode("ascii"),"history":history}))
"""
    name="v3-retained-observability-browser"
    retained.cmd("create","--name",name,"--network","container:"+grafana_cid,*retained.SECURE,
                 "--shm-size","256m","--tmpfs","/tmp:rw,nosuid,nodev,size=512m",
                 "-e","HOME=/tmp","-e","V3_GRAFANA_PASSWORD","--entrypoint","python",
                 browser_ref,"-c",script,json.dumps(expected,sort_keys=True),json.dumps(history_start),json.dumps(plan),env=env)
    row=retained.inspect("container",name)
    require(row["Image"]==browser_id
            and row["HostConfig"]["NetworkMode"]=="container:"+grafana_cid
            and row["HostConfig"]["ReadonlyRootfs"] and not row["HostConfig"]["Privileged"]
            and not any(m["Type"]=="bind" for m in row["Mounts"]),"browser scope")
    try:
        data=retained.cmd("start","-a",name,timeout=240)
    except (subprocess.CalledProcessError,subprocess.TimeoutExpired) as exc:
        # Keep only phase markers from the fixed browser script, never raw logs.
        raw_error=exc.stderr or b""
        allowed={"PLAYWRIGHT","HEALTH","LOGIN","DASHBOARD_API","DATASOURCE_PROXY","NAVIGATION",
                 "PAGE_IDENTITY","TITLE_RUNS","TITLE_TWIN","TITLE_EVIDENCE","TITLE_LIFECYCLE",
                 "HISTORY_RANGE","HISTORY_INVENTORY","HISTORY_QUERY","HISTORY_POINTS","HISTORY_DOM","PANEL_TITLES","STAT_AIOPS_RUNS_TOTAL","STAT_AIOPS_TWIN_NODES",
                 "STAT_AIOPS_EVIDENCE_TOTAL","SCREENSHOT"}
        phases=[m.decode("ascii") for m in re.findall(rb"(?m)^GRAFANA_PHASE:([A-Z_]+)\r?$",raw_error)
                if m.decode("ascii") in allowed]
        phase=phases[-1] if phases else "PROCESS_START"
        print(json.dumps({"classification":"V3_E17_GRAFANA_CAPTURE_FAILURE","source_sha":source,
              "run_id":rid,"phase":phase,"timeout":isinstance(exc,subprocess.TimeoutExpired),
              "production_authorized":False}),flush=True)
        raise RuntimeError("native Grafana browser capture unavailable: "+phase) from None
    require(len(data)<=8*1024*1024,"bounded native screenshot")
    parsed=json.loads(data)
    require(set(parsed)=={"metrics","png","history"} and parsed["metrics"]==expected
            and (history_start is None or set(parsed["history"])==set(plan)),"metric identity")
    raw=base64.b64decode(parsed["png"],validate=True)
    require(len(raw)<=6*1024*1024 and raw[:8]==b"\x89PNG\r\n\x1a\n"
            and struct.unpack(">II",raw[16:24])==(1920,1080),"desktop PNG")
    filename="grafana-retained-1920x1080.png"
    with (out/filename).open("xb") as f:f.write(raw)
    result={"result":"PASS","source_sha":source,"run_id":rid,
            "dashboard_uid":"aiops-v3-lab","metrics":expected,"aggregate_only":True,
            "grafana_image_id":grafana["Image"],"browser_image_id":row["Image"],
            "capture":filename,"sha256":hashlib.sha256(raw).hexdigest(),
            "width":1920,"height":1080,"production_authorized":False,
            "history":parsed["history"],"history_start":history_start}
    with (out/"grafana-retained-capture.json").open("x") as f:json.dump(result,f,sort_keys=True)
    return result
