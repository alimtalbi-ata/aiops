"""Read the three verified phase medians through native Prometheus and Grafana.

Called only inside the existing source-bound disposable E17 observability
companion, after its five-target historical dashboard has been qualified.
This is a terminal snapshot, never a historical replay.
"""
import base64
import hashlib
import json
import re
import struct
from named_e17_glpi_projection import require, digest
from named_e17_measured_assets import JOB, TARGET, UID, EXPORTER, stage, activate
from named_e17_measured_dashboard import METRIC, PHASES

PROBE=r"""import json,sys,time,math
from urllib.request import urlopen
from urllib.parse import urlencode
spec=json.loads(sys.argv[1])
origin='http://127.0.0.1:9090'
def get(path,params=None):
    if params:path+='?'+urlencode(params)
    with urlopen(origin+path,timeout=5) as r:
        raw=r.read(4194305)
        assert len(raw)<=4194304
        return json.loads(raw)
for i in range(60):
    try:
        targets=get('/api/v1/targets')['data']['activeTargets']
        assert len(targets)==6 and {x['labels']['job'] for x in targets}==set(spec['jobs'])
        assert all(x['health']=='up' for x in targets)
        snapshot=next(x for x in targets if x['labels']['job']==spec['job'])
        assert snapshot['labels']['instance']==spec['target']
        doc=get('/api/v1/query',{'query':spec['selector']})
        assert doc['status']=='success' and doc['data']['resultType']=='vector'
        rows=doc['data']['result']
        assert len(rows)==3 and {x['metric']['phase'] for x in rows}==set(spec['values'])
        observed={}
        for x in rows:
            m=x['metric'];p=m['phase'];value=float(x['value'][1])
            assert m['run_id']==spec['run_id'] and m['source_sha']==spec['source_sha']
            assert m['job']==spec['job'] and m['instance']==spec['target']
            assert m['snapshot_scope']=='terminal_lab'
            assert math.isfinite(value) and math.isclose(value,spec['values'][p],rel_tol=0,abs_tol=1e-9)
            observed[p]=value
        print(json.dumps({'values':observed,'targets':sorted(spec['jobs'])}))
        break
    except Exception:
        if i==59:raise RuntimeError('verified snapshot native scrape unavailable') from None
        time.sleep(2)
"""

BROWSER=r"""import base64,json,math,os,re,sys,time
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright
spec=json.loads(sys.argv[1])
origin='http://127.0.0.1:3000'
host='127.0.0.1:3000'
def phase(name):print('E17_MEASURED_PHASE:'+name,flush=True)
phase('PLAYWRIGHT')
with sync_playwright() as pw:
    browser=pw.chromium.launch(args=['--no-sandbox'])
    ctx=browser.new_context(viewport={'width':1920,'height':1080},device_scale_factor=1,
                           locale='en-US',timezone_id='UTC',service_workers='block',accept_downloads=False)
    def fence(route):
        q=route.request;u=urlsplit(q.url)
        if (u.scheme,u.netloc)==('http',host) and (q.method in ('GET','HEAD')
                or (q.method=='POST' and u.path in ('/login','/api/ds/query'))):
            route.continue_()
        else:route.abort()
    ctx.route('**/*',fence)
    page=ctx.new_page()
    phase('LOGIN')
    page.goto(origin+'/login',wait_until='domcontentloaded')
    page.locator('input[name="user"]').fill('admin')
    page.locator('input[name="password"]').fill(os.environ['V3_GRAFANA_PASSWORD'])
    page.get_by_role('button',name=re.compile('log in|sign in',re.I)).click()
    page.wait_for_url(lambda u:urlsplit(u).netloc==host and urlsplit(u).path!='/login',timeout=30000)
    phase('PROVISIONING')
    for i in range(45):
        try:
            r=ctx.request.get(origin+'/api/dashboards/uid/'+spec['uid'],timeout=3000)
            if r.ok:break
        except Exception:pass
        time.sleep(2)
    else:raise RuntimeError('measured dashboard provisioning unavailable')
    phase('DASHBOARD_CONTRACT')
    doc=r.json();d=doc['dashboard'];canonical=doc['meta']['url']
    assert d['uid']==spec['uid'] and len(d['panels'])==1 and d['editable'] is False
    assert re.fullmatch(r'/d/'+spec['uid']+r'(?:/[A-Za-z0-9_-]+)?',canonical)
    panel=d['panels'][0]
    assert panel['id']==101 and panel['type']=='bargauge' and panel['title']==spec['panel_title']
    assert [(t['expr'],t['legendFormat'],t['instant'],t['range']) for t in panel['targets']]==[
        (t['expr'],t['legendFormat'],True,False) for t in spec['targets']]
    phase('PROXY_VALUES')
    values={}
    for target in spec['targets']:
        p=target['legendFormat'].lower()
        r=ctx.request.get(origin+'/api/datasources/proxy/uid/v3-lab-prometheus/api/v1/query',
                          params={'query':target['expr']},timeout=10000)
        assert r.ok
        j=r.json()
        assert j['status']=='success' and j['data']['resultType']=='vector'
        row,=j['data']['result']
        assert row['metric']['run_id']==spec['run_id'] and row['metric']['source_sha']==spec['source_sha']
        assert row['metric']['phase']==p and row['metric']['job']==spec['job']
        value=float(row['value'][1])
        assert math.isfinite(value) and math.isclose(value,spec['values'][p],rel_tol=0,abs_tol=1e-9)
        values[p]=value
    phase('NAVIGATION')
    response=page.goto(origin+canonical+'?orgId=1&from=now-5m&to=now',wait_until='domcontentloaded')
    assert response is not None and response.ok and urlsplit(page.url).netloc==host
    phase('PANEL_VISIBLE')
    title=page.get_by_text(spec['panel_title'],exact=True).first
    title.wait_for(state='visible',timeout=30000)
    panel=title.locator("xpath=ancestor::*[@data-panelid][1]")
    if not panel.count():
        panel=title.locator("xpath=ancestor::*[@data-testid and contains(@data-testid,'Panel')][last()]")
    assert panel.count()==1,"native panel identity"
    phase('VISIBLE_VALUES')
    for key in ('baseline','incident','recovery'):
        panel.get_by_text(key.upper(),exact=True).first.wait_for(state='visible',timeout=30000)
        formatted=f"{values[key]:.3f}"
        panel.get_by_text(re.compile(r'^'+re.escape(formatted)+r'\s*(?:ms)?(animations='disabled',full_page=False)
    browser.close()
    print(json.dumps({'values':values,'png':base64.b64encode(png).decode('ascii')}))
"""


def run_once(docker, root, source, core, report, dirs, images, prom, graf, network, envfile, emit):
    """Reuse the companion's pinned image identities and private network."""
    require(re.fullmatch(r"[a-f0-9]{40}",source) and network=="v3-e17-observability-ci_observability",
            "source-bound measured companion")
    require(docker("network","inspect",network,"--format","{{.Internal}}").strip()==b"true","private network")
    browser=images["enterprise-browser"]["engine_image_id"]
    require(images["enterprise-browser"]["reference"]==browser
            and re.fullmatch(r"sha256:[a-f0-9]{64}",browser),"immutable browser")
    b,=json.loads(docker("image","inspect",browser))
    require(b["Id"]==browser and b["Config"]["Labels"]["org.opencontainers.image.revision"]==source,
            "browser revision")
    def check_services():
        for role,cid in (("prometheus",prom),("grafana",graf)):
            require(re.fullmatch(r"[a-f0-9]{64}",cid),"companion container")
            row,=json.loads(docker("inspect","--type","container",cid))
            require(row["State"]["Running"] and row["Image"]==images[role]["engine_image_id"]
                    and network in row["NetworkSettings"]["Networks"]
                    and not row["HostConfig"]["PortBindings"] and not row["HostConfig"]["Privileged"],
                    "foreign companion")
    check_services()
    name="e17-verified-snapshot"
    require(not docker("ps","-aq","--filter","name=^/"+name+"$").strip(),"existing snapshot exporter")
    staged=stage(dirs,core,report,source)
    receipt=staged["measurement"]
    rid=receipt["run_id"]
    exporter=None
    browser_name="v3-e17-measured-browser"
    require(not docker("ps","-aq","--filter","name=^/"+browser_name+"$").strip(),"existing measured browser")
    common=("--pull","never","--user","1000:1000","--read-only","--cap-drop","ALL",
            "--security-opt","no-new-privileges:true")
    try:
        exporter=docker("run","-d","--name",name,"--network",network,*common,
            "--mount",f"type=bind,source={dirs['exporter'].resolve()},target=/snapshot,readonly",
            "--entrypoint","python",browser,"-B","-c",EXPORTER).decode().strip()
        row,=json.loads(docker("inspect","--type","container",exporter))
        require(row["Image"]==browser and row["State"]["Running"]
                and set(row["NetworkSettings"]["Networks"])=={network}
                and not row["HostConfig"]["PortBindings"] and row["HostConfig"]["ReadonlyRootfs"]
                and not row["HostConfig"]["Privileged"]
                and len(row["Mounts"])==1 and row["Mounts"][0]["Destination"]=="/snapshot"
                and row["Mounts"][0]["RW"] is False,"exporter isolation")
        activated=activate(dirs,staged)
        emit("named-e17-measured-assets.json",activated)
        dashboard=json.loads((dirs["dashboards"]/"e17-measured.json").read_text())
        panel,=dashboard["panels"]
        spec={"source_sha":source,"run_id":rid,"uid":UID,"job":JOB,"target":TARGET,
              "values":receipt["median_ms"],"panel_title":panel["title"],"targets":panel["targets"],
              "jobs":["v3-core","v3-twin","v3-evidence","v3-policy","v3-worker",JOB],
              "selector":METRIC+'{run_id="'+rid+'",source_sha="'+source+'",job="'+JOB+'"}'}
        got=json.loads(docker("run","--rm","--network","container:"+prom,*common,
            "--entrypoint","python",browser,"-B","-c",PROBE,json.dumps(spec),timeout=200))
        require(got=={"values":receipt["median_ms"],"targets":sorted(spec["jobs"])},"native scrape mismatch")
        emit("named-e17-measured-prometheus.json",{"classification":"V3_E17_MEASURED_NATIVE_PROMETHEUS",
             "source_sha":source,"run_id":rid,"median_ms":got["values"],"targets":got["targets"],
             "metrics_sha256":staged["metrics_sha256"],"snapshot_only":True,
             "historical_samples":False,"production_authorized":False,"result":"PASS"})
        docker("create","--name",browser_name,"--network","container:"+graf,*common,
               "--shm-size","256m","--tmpfs","/tmp:rw,nosuid,nodev,size=512m,mode=1777","-e","HOME=/tmp",
               "--env-file",str(envfile),"--entrypoint","python",browser,"-B","-c",BROWSER,json.dumps(spec))
        try:
            row,=json.loads(docker("inspect","--type","container",browser_name))
            require(row["Image"]==browser and row["HostConfig"]["NetworkMode"]=="container:"+graf
                    and row["HostConfig"]["ReadonlyRootfs"] and not row["HostConfig"]["Privileged"]
                    and not any(m["Type"]=="bind" for m in row["Mounts"]),"measured browser scope")
            allowed={"PLAYWRIGHT","LOGIN","PROVISIONING","DASHBOARD_CONTRACT","PROXY_VALUES",
                     "NAVIGATION","PANEL_VISIBLE","VISIBLE_VALUES","SCREENSHOT"}
            def markers(raw):
                return [m.decode("ascii") for m in re.findall(rb"(?m)^E17_MEASURED_PHASE:([A-Z_]+)\r?$",raw)
                        if m.decode("ascii") in allowed]
            try:
                raw=docker("start","-a",browser_name,timeout=300)
            except Exception:
                try: seen=markers(docker("logs",browser_name,timeout=10))
                except Exception: seen=[]
                last=seen[-1] if seen else "PROCESS_START"
                diagnostic={"classification":"V3_E17_MEASURED_BROWSER_FAILURE",
                            "source_sha":source,"run_id":rid,"phase":last,
                            "production_authorized":False}
                print(json.dumps(diagnostic,sort_keys=True),flush=True)
                raise RuntimeError("native measured Grafana unavailable: "+last) from None
            require(0<len(raw)<=6*1024*1024 and markers(raw)[-1:]==["SCREENSHOT"],
                    "bounded screenshot envelope")
            lines=[line for line in raw.splitlines() if not line.startswith(b"E17_MEASURED_PHASE:")]
            require(len(lines)==1,"one native measured screenshot envelope")
            capture=json.loads(lines[0])
            require(set(capture)=={"values","png"} and capture["values"]==receipt["median_ms"],
                    "Grafana proxy mismatch")
            png=base64.b64decode(capture["png"],validate=True)
            require(24<len(png)<=4*1024*1024 and png[:16]==bytes.fromhex("89504e470d0a1a0a0000000d49484452")
                    and struct.unpack(">II",png[16:24])==(1920,1080),"desktop PNG")
            check_services()
            filename="grafana-e17-measured-1920x1080.png"
            with (root/filename).open("xb") as f:f.write(png)
            emit("named-e17-measured-grafana.json",{"classification":"V3_E17_MEASURED_NATIVE_GRAFANA",
                 "source_sha":source,"run_id":rid,"dashboard_uid":UID,"dashboard_sha256":staged["dashboard_sha256"],
                 "metrics_sha256":staged["metrics_sha256"],"median_ms":capture["values"],
                 "grafana_image_id":images["grafana"]["engine_image_id"],"browser_image_id":browser,
                 "capture":filename,"sha256":hashlib.sha256(png).hexdigest(),"width":1920,"height":1080,
                 "snapshot_only":True,"historical_samples":False,"production_authorized":False,"result":"PASS"})
        finally:docker("rm","-f",browser_name,timeout=30)
    finally:
        if exporter is not None:docker("rm","-f",name,timeout=30)
)).first.wait_for(state='visible',timeout=30000)
    assert panel.get_by_text('No data',exact=True).count()==0
    assert urlsplit(page.url).path==canonical
    phase('SCREENSHOT')
    png=page.screenshot(animations='disabled',full_page=False)
    browser.close()
    print(json.dumps({'values':values,'png':base64.b64encode(png).decode('ascii')}))
"""


def run_once(docker, root, source, core, report, dirs, images, prom, graf, network, envfile, emit):
    """Reuse the companion's pinned image identities and private network."""
    require(re.fullmatch(r"[a-f0-9]{40}",source) and network=="v3-e17-observability-ci_observability",
            "source-bound measured companion")
    require(docker("network","inspect",network,"--format","{{.Internal}}").strip()==b"true","private network")
    browser=images["enterprise-browser"]["engine_image_id"]
    require(images["enterprise-browser"]["reference"]==browser
            and re.fullmatch(r"sha256:[a-f0-9]{64}",browser),"immutable browser")
    b,=json.loads(docker("image","inspect",browser))
    require(b["Id"]==browser and b["Config"]["Labels"]["org.opencontainers.image.revision"]==source,
            "browser revision")
    def check_services():
        for role,cid in (("prometheus",prom),("grafana",graf)):
            require(re.fullmatch(r"[a-f0-9]{64}",cid),"companion container")
            row,=json.loads(docker("inspect","--type","container",cid))
            require(row["State"]["Running"] and row["Image"]==images[role]["engine_image_id"]
                    and network in row["NetworkSettings"]["Networks"]
                    and not row["HostConfig"]["PortBindings"] and not row["HostConfig"]["Privileged"],
                    "foreign companion")
    check_services()
    name="e17-verified-snapshot"
    require(not docker("ps","-aq","--filter","name=^/"+name+"$").strip(),"existing snapshot exporter")
    staged=stage(dirs,core,report,source)
    receipt=staged["measurement"]
    rid=receipt["run_id"]
    exporter=None
    browser_name="v3-e17-measured-browser"
    require(not docker("ps","-aq","--filter","name=^/"+browser_name+"$").strip(),"existing measured browser")
    common=("--pull","never","--user","1000:1000","--read-only","--cap-drop","ALL",
            "--security-opt","no-new-privileges:true")
    try:
        exporter=docker("run","-d","--name",name,"--network",network,*common,
            "--mount",f"type=bind,source={dirs['exporter'].resolve()},target=/snapshot,readonly",
            "--entrypoint","python",browser,"-B","-c",EXPORTER).decode().strip()
        row,=json.loads(docker("inspect","--type","container",exporter))
        require(row["Image"]==browser and row["State"]["Running"]
                and set(row["NetworkSettings"]["Networks"])=={network}
                and not row["HostConfig"]["PortBindings"] and row["HostConfig"]["ReadonlyRootfs"]
                and not row["HostConfig"]["Privileged"]
                and len(row["Mounts"])==1 and row["Mounts"][0]["Destination"]=="/snapshot"
                and row["Mounts"][0]["RW"] is False,"exporter isolation")
        activated=activate(dirs,staged)
        emit("named-e17-measured-assets.json",activated)
        dashboard=json.loads((dirs["dashboards"]/"e17-measured.json").read_text())
        panel,=dashboard["panels"]
        spec={"source_sha":source,"run_id":rid,"uid":UID,"job":JOB,"target":TARGET,
              "values":receipt["median_ms"],"panel_title":panel["title"],"targets":panel["targets"],
              "jobs":["v3-core","v3-twin","v3-evidence","v3-policy","v3-worker",JOB],
              "selector":METRIC+'{run_id="'+rid+'",source_sha="'+source+'",job="'+JOB+'"}'}
        got=json.loads(docker("run","--rm","--network","container:"+prom,*common,
            "--entrypoint","python",browser,"-B","-c",PROBE,json.dumps(spec),timeout=200))
        require(got=={"values":receipt["median_ms"],"targets":sorted(spec["jobs"])},"native scrape mismatch")
        emit("named-e17-measured-prometheus.json",{"classification":"V3_E17_MEASURED_NATIVE_PROMETHEUS",
             "source_sha":source,"run_id":rid,"median_ms":got["values"],"targets":got["targets"],
             "metrics_sha256":staged["metrics_sha256"],"snapshot_only":True,
             "historical_samples":False,"production_authorized":False,"result":"PASS"})
        docker("create","--name",browser_name,"--network","container:"+graf,*common,
               "--shm-size","256m","--tmpfs","/tmp:rw,nosuid,nodev,size=512m,mode=1777","-e","HOME=/tmp",
               "--env-file",str(envfile),"--entrypoint","python",browser,"-B","-c",BROWSER,json.dumps(spec))
        try:
            row,=json.loads(docker("inspect","--type","container",browser_name))
            require(row["Image"]==browser and row["HostConfig"]["NetworkMode"]=="container:"+graf
                    and row["HostConfig"]["ReadonlyRootfs"] and not row["HostConfig"]["Privileged"]
                    and not any(m["Type"]=="bind" for m in row["Mounts"]),"measured browser scope")
            raw=docker("start","-a",browser_name,timeout=300)
            require(0<len(raw)<=6*1024*1024,"bounded screenshot envelope")
            capture=json.loads(raw)
            require(set(capture)=={"values","png"} and capture["values"]==receipt["median_ms"],
                    "Grafana proxy mismatch")
            png=base64.b64decode(capture["png"],validate=True)
            require(24<len(png)<=4*1024*1024 and png[:16]==bytes.fromhex("89504e470d0a1a0a0000000d49484452")
                    and struct.unpack(">II",png[16:24])==(1920,1080),"desktop PNG")
            check_services()
            filename="grafana-e17-measured-1920x1080.png"
            with (root/filename).open("xb") as f:f.write(png)
            emit("named-e17-measured-grafana.json",{"classification":"V3_E17_MEASURED_NATIVE_GRAFANA",
                 "source_sha":source,"run_id":rid,"dashboard_uid":UID,"dashboard_sha256":staged["dashboard_sha256"],
                 "metrics_sha256":staged["metrics_sha256"],"median_ms":capture["values"],
                 "grafana_image_id":images["grafana"]["engine_image_id"],"browser_image_id":browser,
                 "capture":filename,"sha256":hashlib.sha256(png).hexdigest(),"width":1920,"height":1080,
                 "snapshot_only":True,"historical_samples":False,"production_authorized":False,"result":"PASS"})
        finally:docker("rm","-f",browser_name,timeout=30)
    finally:
        if exporter is not None:docker("rm","-f",name,timeout=30)
