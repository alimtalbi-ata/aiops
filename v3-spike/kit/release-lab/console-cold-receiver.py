"""Independent cold receiver for exact console producer 47424226909, no builds."""
import base64,hashlib,json,os,pathlib,re,secrets,subprocess,sys,time
from urllib.error import HTTPError
from urllib.parse import urlencode,urlsplit
from urllib.request import build_opener,ProxyHandler,HTTPRedirectHandler,Request
from distribution_manifest import verify,CONSOLE_CLASSIFICATION,ENTERPRISE_CONSOLE_CLASSIFICATION
from oci_transport import read_bom
from oci_envelope import unpack
from oci_import import restore
from sbom_contract import verify as verify_sbom
import runpy

SOURCE="5d2c44a6fbf96bd6f5b4ebcd6042f69cd201c9a6"
PRODUCER="dc0ab01978ede5be8fab3536ebe92b8d06109906"
KEY="sha256:bb74b7533b36197fb3ee9560d4cbbe8b619755e964fac1198f089ce13ed8200d"
DAEMON="4652cd30-72c1-44b6-baec-b0b0cf859eb0"
BOM="sha256:f7eb5b0c9fab86fef478632b80e6f65580c0fd529b352e571ca5147dc3a8769e"
ARCHIVE="sha256:41856b3f043e54d9318a4e21c030b1447a910d1166178052528fa62830c4e6c8"
SERVICES=set("postgres core twin evidence policy temporal-postgres temporal worker gamma temporal-ui prometheus grafana alertmanager".split())
ROOT=pathlib.Path("/tmp/aiops-v3-rootless-ci")

def require(ok,msg):
    if not ok: raise RuntimeError(msg)

def digest(p):
    require(p.is_file() and not p.is_symlink(),"regular file required")
    with p.open("rb") as f: return "sha256:"+hashlib.file_digest(f,"sha256").hexdigest()

def write(p,obj):
    with p.open("x") as f: json.dump(obj,f,sort_keys=True,indent=2);f.write("\n")

def docker(*args):
    return subprocess.check_output(["docker",*args],timeout=300,text=True).strip()

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None

def get(origin,path,headers=None,parse=True):
    u=urlsplit(origin)
    require(u.scheme=="http" and u.hostname=="127.0.0.1" and u.port not in (None,7770,7777,7790)
            and origin==f"http://127.0.0.1:{u.port}","loopback")
    with build_opener(ProxyHandler({}),NoRedirect()).open(Request(origin+path,headers=headers or {}),timeout=10) as r:
        raw=r.read(4194305)
        require(r.status==200 and len(raw)<=4194304,"bounded HTTP")
        return json.loads(raw) if parse else raw

def dashboard_contract(doc):
    """Compare query-bearing panel identity, not Grafana-managed metadata."""
    require(doc["uid"]=="aiops-v3-lab","dashboard UID")
    panels=doc["panels"]
    require(isinstance(panels,list) and 7<=len(panels)<=50,"dashboard panel inventory")
    expected_ds={"type":"prometheus","uid":"v3-lab-prometheus"}
    result={}
    for panel in panels:
        pid=panel["id"]
        require(type(pid) is int and pid>0 and pid not in result,"dashboard panel identity")
        require(panel["type"] in ("stat","timeseries") and isinstance(panel["title"],str)
                and bool(panel["title"]),"dashboard panel type")
        require(panel["datasource"]==expected_ds,"dashboard datasource")
        targets={}
        require(isinstance(panel["targets"],list) and 1<=len(panel["targets"])<=20,"dashboard query inventory")
        for t in panel["targets"]:
            ref=t["refId"];expr=t["expr"]
            require(isinstance(ref,str) and re.fullmatch(r"[A-Z][A-Z0-9]*",ref)
                    and ref not in targets and isinstance(expr,str) and bool(expr),"dashboard query identity")
            require(t.get("datasource",panel["datasource"])==expected_ds,"dashboard query datasource")
            instant=t.get("instant",False)
            range_query=t.get("range",not instant)
            hidden=t.get("hide",False)
            require(all(type(v) is bool for v in (instant,range_query,hidden)) and not hidden,
                    "dashboard query mode")
            targets[ref]={"expr":expr,"instant":instant,"range":range_query}
        result[pid]={"type":panel["type"],"title":panel["title"],"targets":targets}
    require(set(range(1,8))<=set(result),"dashboard baseline panels")
    return result


def main(*, operator_root=None):
    # Keep the qualified historical tuple as the default. A successor must
    # supply all independently reviewed identities together, never infer them
    # from the archive that is about to be verified.
    global SOURCE, PRODUCER, KEY, DAEMON, BOM, ARCHIVE, ROOT
    enterprise = len(sys.argv)>1 and sys.argv[1]=='--enterprise'
    if enterprise: sys.argv.pop(1)
    business=enterprise and len(sys.argv)>1 and sys.argv[1]=='--business'
    if business: sys.argv.pop(1)
    require(not enterprise or len(sys.argv)==9,'enterprise requires explicit tuple')
    appliances={'e17-target','capacity-client','enterprise-owner','enterprise-browser'} if enterprise else set()
    expected_images=SERVICES | appliances
    producer_run=47424226909
    if len(sys.argv)!=1:
        require(len(sys.argv)==9 and sys.argv[1]=="--expected-tuple","explicit receiver tuple required")
        source,producer,key,daemon,bom_hash,archive_hash,run=sys.argv[2:]
        require(all(re.fullmatch(r"[a-f0-9]{40}",v) for v in (source,producer)),"candidate identities")
        require(all(re.fullmatch(r"sha256:[a-f0-9]{64}",v) for v in (key,bom_hash,archive_hash)),"candidate digests")
        require(re.fullmatch(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}",daemon),"producer daemon identity")
        require(re.fullmatch(r"[1-9][0-9]{0,19}",run),"producer run identity")
        SOURCE,PRODUCER,KEY,DAEMON,BOM,ARCHIVE=source,producer,key,daemon,bom_hash,archive_hash
        producer_run=int(run)
    operator=operator_root is not None
    if operator:
        # Explicit local entrypoint only; never broaden the existing CI path.
        ROOT=pathlib.Path(operator_root)
        require(os.environ.get("GITHUB_ACTIONS")!="true"
                and ROOT==pathlib.Path.home().resolve()/".local/share/aiops-v3-lab"
                and not os.getenv("DOCKER_CONTEXT") and not os.getenv("DOCKER_TLS_VERIFY")
                and KEY=="sha256:aadcf19917baef5e27929750be60b58e4a3d82bc00ca6a26588c975629d37b55"
                and DAEMON=="6b558e72-7d63-4878-81d1-20f370c0229e"
                and BOM=="sha256:8b933e21a96d891039d4fcf73a9036e0970a0a9cd9d87105b8a6904020f9662b"
                and ARCHIVE=="sha256:fe1cba4e3facff124487213c7a3c3cad989d0886777eb7d5c10066ed9db54705",
                "dedicated local operator LAB required")
    else:
        require(os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted"
                and os.environ.get("GITHUB_REF_NAME")=="qa/v3-enterprise-consolidated-cold-20261207","isolated CI only")
    require(enterprise and not business and os.getuid()!=0
        and SOURCE==PRODUCER=="5b3c3a0efd0f1f11110053a6d483cfa2439616ed" and producer_run==47819922463
        and os.environ["DOCKER_HOST"]==f"unix:///run/user/{os.getuid()}/docker.sock","exact LAB receiver only")
    require(ROOT.resolve()==ROOT and ROOT.stat().st_uid==os.getuid() and not ROOT.stat().st_mode & 0o077,"private root")
    require("name=rootless" in docker("info","--format","{{json .SecurityOptions}}")
        and docker("info","--format","{{.DockerRootDir}}")==str(ROOT/"docker-data"),"daemon")
    cold=docker("info","--format","{{.ID}}")
    require(cold!=DAEMON and all(not docker(*a) for a in (("image","ls","-aq"),("container","ls","-aq"),("volume","ls","-q"))),"cold daemon")
    inbox=ROOT/"receiver-inbox";proof=inbox/"proof";bundle=inbox/"bundle"
    out=ROOT/"receiver-proof";out.mkdir(mode=0o700)
    require(all(not p.is_symlink() for p in inbox.rglob("*")),"no symlinks")
    auth=proof/"auth"
    signed=verify(auth/"manifest.json",auth/"manifest.sig",auth/"public.der",KEY,SOURCE,DAEMON,classification=ENTERPRISE_CONSOLE_CLASSIFICATION if enterprise else CONSOLE_CLASSIFICATION)
    doc=signed["statement"]
    require(doc["bom_sha256"]==BOM and doc["archive_sha256"]==ARCHIVE,"exact tuple")
    require(digest(proof/"image-bom.json")==BOM and digest(bundle/("enterprise-console-bom.json" if enterprise else "console-distribution-bom.json"))==BOM,"BOM binding")
    require(digest(bundle/"console-distribution-manifest.json")==doc["support_manifest_sha256"]
            and digest(proof/"console-release-bind.py")==doc["support_verifier_sha256"]
            and digest(proof/"sbom/index.json")==doc["sbom_index_sha256"],"signed metadata")
    m=json.loads((bundle/"console-distribution-manifest.json").read_text())
    require(m["source_sha"]==SOURCE and m["producer_checkout_sha"]==PRODUCER and m["production_authorized"] is False,"source tuple")
    actual={p.relative_to(bundle).as_posix():digest(p)[7:] for p in bundle.rglob("*") if p.is_file() and p.name!="console-distribution-manifest.json"}
    require(actual==m["files"],"bundle closure")
    if business:
        require({"enterprise_oci_campaign.sh","compose.enterprise-proxy-lab.yml",
                 "compose.gamma-history-lab.yml"}<=set(actual),"signed business support missing")
    bom=read_bom((proof/"image-bom.json").read_bytes())
    require(set(bom["images"])==expected_images and bom["classification"]==("DISPOSABLE_POC_ENTERPRISE_CONSOLE_IMAGE_BOM" if enterprise else "DISPOSABLE_POC_CONSOLE_IMAGE_BOM") and bom["source_sha"]==SOURCE,"profile")
    write(out/"signature.json",signed)
    write(out/"sbom.json",verify_sbom(proof/"image-bom.json",proof/"sbom"))
    content=ROOT/"receiver-content"
    write(out/"unpack.json",unpack(ROOT/"receiver-archive"/"content.tar",content,ARCHIVE,BOM))
    require((content/"image-bom.json").read_bytes()==(proof/"image-bom.json").read_bytes(),"archive BOM")
    reg=doc["registry_reference"]
    require(re.fullmatch(r"docker\.io/library/registry@sha256:[a-f0-9]{64}",reg),"registry")
    docker("pull","--platform","linux/amd64",reg)
    docker("run","-d","--pull","never","--name","v3-console-cold-registry","-p","127.0.0.1:15080:5000",reg)
    for i in range(30):
        try: get("http://127.0.0.1:15080","/v2/");break
        except Exception:
            if i==29: raise
            time.sleep(1)
    restored=restore(content,BOM,port=15080)
    require(restored["manifests"]=={s:r["manifest_digest"] for s,r in bom["images"].items()},"restored manifests")
    write(out/"restore.json",restored)
    reader=runpy.run_path(str(bundle/"poc-image-bom.py"))["platform_config"]
    images={}
    for name,row in sorted(bom["images"].items()):
        ref=row["reference"]
        require(subprocess.run(["docker","image","inspect",ref],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode!=0,"not a cold pull")
        docker("pull","--platform","linux/amd64",ref)
        info=json.loads(docker("image","inspect",ref))[0]
        require(info["Os"]=="linux" and info["Architecture"]=="amd64" and ref in info["RepoDigests"] and reader(ref,ROOT)==row["config_digest"],"image identity")
        images[name]={"reference":ref,"engine_image_id":info["Id"],"config_digest":row["config_digest"]}
    write(out/"cold-images.json",images)
    # Private ZIP extraction uses 0600. Only signed, read-only bind inputs
    # must be readable by the remapped non-root container users.
    bind_inputs=("sql/001_schema.sql","sql/004_operational_model.sql",
        "sql/008_event_idempotency.sql","sql/poc-execution-receipts.sql",
        "multiconsole/alert-prometheus.yml","multiconsole/alert-rules.yml",
        "multiconsole/alertmanager.yml","observability/grafana-datasource.yml",
        "observability/grafana-provider.yml","observability/grafana-dashboard.json")
    for n in bind_inputs:
        p=bundle/n
        require(n in actual and digest(p)[7:]==actual[n],"signed bind input")
        p.chmod(0o644)
    env={k:v for k,v in os.environ.items() if not k.startswith(("COMPOSE_","V3_"))}
    env.update(V3_DB_PASSWORD=secrets.token_hex(24),V3_LAB_TOKEN=secrets.token_hex(32),V3_GRAFANA_PASSWORD=secrets.token_hex(32))
    if operator:
        from distribution_manifest import write_new,canonical
        write_new(ROOT/"operator-credentials.json",canonical({k:env[k] for k in ("V3_DB_PASSWORD","V3_LAB_TOKEN","V3_GRAFANA_PASSWORD")}))
    else:
        for k in ("V3_DB_PASSWORD","V3_LAB_TOKEN","V3_GRAFANA_PASSWORD"): print("::add-mask::"+env[k],flush=True)
    compose=["docker","compose","--project-name","v3-console-cold-ci","-f",str(bundle/"compose.yml"),"-f",str(bundle/"compose.consoles.yml")]
    def run(*a,stdin=None,timeout=600):
        return subprocess.check_output([*compose,*a],input=stdin,env=env,cwd=bundle,timeout=timeout,stderr=subprocess.PIPE)
    cfg=json.loads(run("config","--format","json"))
    require(set(cfg["services"])==SERVICES and cfg["networks"]["backend"]["internal"] and cfg["networks"]["observability"]["internal"],"network closure")
    for n,row in cfg["services"].items():
        require(row["image"]==images[n]["reference"] and "build" not in row and not row.get("privileged") and not row.get("devices") and not row.get("network_mode"),"unsafe service")
        for p in row.get("ports",[]): require(p["host_ip"]=="127.0.0.1","loopback exposure")
        for v in row.get("volumes",[]):
            if v["type"]=="bind":
                require(pathlib.Path(v["source"]).resolve().is_relative_to(bundle.resolve()) and v.get("read_only") is True,"bind fence")
            require(v["target"]!="/var/run/docker.sock","socket")
    keep_running=False
    try:
        try:
            run("up","-d","--no-build","--pull","never","--wait","--wait-timeout","300")
        except (subprocess.CalledProcessError,subprocess.TimeoutExpired):
            # Never export container environment, raw logs or health output.
            states={}
            for role in sorted(SERVICES):
                try:
                    cid=run("ps","-a","-q",role,timeout=10).decode().strip()
                    if not re.fullmatch(r"[a-f0-9]{12,64}",cid):
                        states[role]={"status":"NOT_CREATED_OR_AMBIGUOUS"}; continue
                    s=json.loads(docker("inspect","--format","{{json .State}}",cid))
                    status=s.get("Status")
                    health=s.get("Health",{}).get("Status")
                    states[role]={"status":status if status in ("created","running","paused","restarting","removing","exited","dead") else "UNKNOWN",
                        "health":health if health in ("starting","healthy","unhealthy") else None,
                        "exit_code":s["ExitCode"] if type(s.get("ExitCode")) is int else None,
                        "oom_killed":s.get("OOMKilled") is True}
                except Exception:
                    states[role]={"status":"DIAGNOSTIC_UNAVAILABLE"}
            write(out/"startup-failure.json",{"classification":"E32_COLD_STARTUP_FAILURE_ONLY","source_sha":SOURCE,
                "producer_run":producer_run,"services":states,"production_authorized":False,"runtime_qualified":False})
            raise
        ids={}
        for n in sorted(SERVICES):
            cid=run("ps","-q",n).decode().strip()
            row=json.loads(docker("inspect",cid))[0]
            require(row["State"]["Running"] and row["Image"]==images[n]["engine_image_id"] and row["Config"]["Image"]==images[n]["reference"],"container identity")
            require(not row["HostConfig"]["Privileged"] and all(p["HostIp"]=="127.0.0.1" and p["HostPort"] not in ("7770","7777","7790") for a in (row["HostConfig"]["PortBindings"] or {}).values() for p in a),"runtime exposure")
            require(set(row["NetworkSettings"]["Networks"])=={"v3-console-cold-ci_"+k for k in cfg["services"][n]["networks"]},"runtime networks")
            health=row["State"].get("Health",{}).get("Status")
            require(n in ("temporal-ui","prometheus","grafana","alertmanager") or health=="healthy","base health")
            ids[n]={"container_id":row["Id"],"image_id":row["Image"],"health":health}
        write(out/"containers.json",ids)
        run("exec","-T","postgres","psql","-v","ON_ERROR_STOP=1","-U","aiops","-d","aiops",stdin=(bundle/"sql/poc-seed.sql").read_bytes())
        def sql(query):
            return json.loads(run("exec","-T","postgres","psql","-v","ON_ERROR_STOP=1","-U","aiops","-d","aiops","-Atc",query))
        def counts():
            return sql("select json_build_object('aiops_runs_total',count(*),'aiops_runs_running',count(*) filter(where status='RUNNING'),'aiops_runs_blocked',count(*) filter(where status='BLOCKED'),'aiops_runs_resolved',count(*) filter(where status='RESOLVED')) from aiops.runs")
        def endpoint(n,p):
            addr=run("port",n,str(p)).decode().strip()
            require(re.fullmatch(r"127\.0\.0\.1:[0-9]+",addr),"actual port")
            return "http://"+addr
        expected=counts()
        dashboard_path=bundle/"observability/grafana-dashboard.json"
        expected_dashboard=dashboard_contract(json.loads(dashboard_path.read_text()))
        prom=endpoint("prometheus",9090);graf=endpoint("grafana",3000)
        am=endpoint("alertmanager",9093);ui=endpoint("temporal-ui",8080);gamma=endpoint("gamma",18080)
        headers={"Authorization":"Basic "+base64.b64encode(("admin:"+env["V3_GRAFANA_PASSWORD"]).encode()).decode()}
        for i in range(60):
            try:
                targets=get(prom,"/api/v1/targets")["data"]["activeTargets"]
                require(len(targets)==5 and {x["labels"]["job"] for x in targets}=={"v3-core","v3-twin","v3-evidence","v3-policy","v3-worker"} and all(x["health"]=="up" for x in targets),"scrapes")
                for name,val in expected.items():
                    q="?"+urlencode({"query":name+'{job="v3-core"}'})
                    for origin,prefix,h in ((prom,"/api/v1/query",None),(graf,"/api/datasources/proxy/uid/v3-lab-prometheus/api/v1/query",headers)):
                        series=get(origin,prefix+q,h)["data"]["result"]
                        require(len(series)==1 and float(series[0]["value"][1])==val,"metric "+name)
                actual_dashboard=dashboard_contract(get(graf,"/api/dashboards/uid/aiops-v3-lab",headers)["dashboard"])
                require(actual_dashboard==expected_dashboard,"dashboard signed panel/query mismatch")
                require(not get(am,"/api/v2/alerts/groups"),"active alerts")
                require(b"<html" in get(ui,"/",parse=False).lower() or b"<!doctype html" in get(ui,"/",parse=False).lower(),"Temporal UI")
                require(bool(get(gamma,"/",parse=False)),"GAMMA")
                break
            except Exception:
                if i==59: raise
                time.sleep(2)
        require(counts()==expected,"SQL changed on consultation")
        # Only the signed archive-only page is staged; no business profile or Worker invocation.
        page=bundle/"e32-cache-archive.html"
        overlay=bundle/"compose.gamma-e32-archive-lab.yml"
        require(actual.get(page.name)=="f629e2658b4ecef4bef97f0d335dac3989ac3d27fea154e980b77bea56aaf770"
                and actual.get(overlay.name)=="e4590c581a56be0334a046de5546503f8ed8bd2de93092fdc2108217337df597","signed historical support")
        raw=page.read_bytes()
        require(len(raw)==6017 and digest(page)[7:]==actual[page.name] and digest(overlay)[7:]==actual[overlay.name],"historical support bytes")
        route="/archives/e32-cache"
        def disabled(origin):
            try: get(origin,route,parse=False)
            except HTTPError as exc:
                require(exc.code==404,"archive must be disabled by default")
            else: raise RuntimeError("archive enabled unexpectedly")
        disabled(gamma)
        mounts=json.loads(docker("inspect","--format","{{json .Mounts}}",ids["gamma"]["container_id"]))
        volume=[v for v in mounts if v["Destination"]=="/audit"]
        require(len(volume)==1 and volume[0]["Type"]=="volume"
                and volume[0]["Name"]=="v3-console-cold-ci_gamma-audit" and volume[0]["RW"] is True,"exact private GAMMA volume")
        run("stop","gamma",timeout=120)
        subprocess.run(["docker","run","--rm","-i","--pull","never","--network","none","--read-only",
                        "--cap-drop","ALL","--security-opt","no-new-privileges","--user","1000:1000",
                        "--mount","type=volume,source="+volume[0]["Name"]+",target=/audit",
                        "--entrypoint","python",images["gamma"]["reference"],"-c",
                        "import hashlib,os,sys; raw=sys.stdin.buffer.read(6018); assert len(raw)==6017 and hashlib.sha256(raw).hexdigest()=='f629e2658b4ecef4bef97f0d335dac3989ac3d27fea154e980b77bea56aaf770'; os.umask(0o077); f=open('/audit/e32-cache-archive.html','xb'); f.write(raw); f.close()"],
                        input=raw,check=True,timeout=60,stdout=subprocess.DEVNULL)
        def archive_run(*args):
            return subprocess.check_output([*compose,"-f",str(overlay),*args],env=env,cwd=bundle,timeout=360,stderr=subprocess.PIPE)
        cfg_archive=json.loads(archive_run("config","--format","json"))
        expected_cfg=json.loads(json.dumps(cfg))
        expected_cfg["services"]["gamma"]["environment"]["AIOPS_V3_GAMMA_E32_ARCHIVE_LAB"]="1"
        require(cfg_archive==expected_cfg,"archive overlay changes more than explicit GAMMA flag")
        archive_run("up","-d","--no-deps","--force-recreate","--no-build","--pull","never","--wait","--wait-timeout","120","gamma")
        active_id=run("ps","-q","gamma").decode().strip()
        active=json.loads(docker("inspect",active_id))[0]
        require(active["Image"]==images["gamma"]["engine_image_id"] and active["Config"]["Image"]==images["gamma"]["reference"]
                and active["Config"]["User"]=="1000:1000" and active["HostConfig"]["ReadonlyRootfs"]
                and not active["HostConfig"]["Privileged"],"archive runtime identity")
        gamma=endpoint("gamma",18080)
        require(get(gamma,route,parse=False)==raw,"signed historical page response")
        require(b'href="/archives/e32-cache"' in get(gamma,"/",parse=False),"archive navigation")
        run("up","-d","--no-deps","--force-recreate","--no-build","--pull","never","--wait","--wait-timeout","120","gamma")
        restored_id=run("ps","-q","gamma").decode().strip()
        restored_gamma=json.loads(docker("inspect",restored_id))[0]
        require(restored_gamma["Image"]==images["gamma"]["engine_image_id"] and restored_gamma["State"]["Running"]
                and restored_gamma["State"]["Health"]["Status"]=="healthy","restored stock GAMMA identity")
        disabled(endpoint("gamma",18080))
        require(all(run("ps","-q",role).decode().strip()==row["container_id"] for role,row in ids.items() if role!="gamma"),"non-GAMMA container changed")
        require(counts()==expected,"SQL counts changed during archive qualification")
        write(out/"gamma-archive.json",{"classification":"V3_SIGNED_GAMMA_ARCHIVE_READBACK_ONLY","result":"PASS",
            "source_sha":SOURCE,"producer_run":producer_run,"receiver_daemon":cold,"image_id":images["gamma"]["engine_image_id"],
            "page_sha256":actual[page.name],"overlay_sha256":actual[overlay.name],"default_disabled_before_after":True,
            "exact_http_bytes":True,"sql_counts_unchanged":True,"business_campaign_executed":False,
            "initial_gamma_container":ids["gamma"]["container_id"],"active_gamma_container":active_id,"restored_gamma_container":restored_id,
            "non_gamma_containers_unchanged":True,
            "browser_qualified":False,"production_authorized":False})
        write(out/"dashboard.json",{"classification":"SIGNED_DASHBOARD_QUERY_READBACK",
            "source_sha":SOURCE,"dashboard_sha256":digest(dashboard_path),
            "panels":len(expected_dashboard),"queries":sum(len(p["targets"]) for p in expected_dashboard.values()),
            "contract":actual_dashboard,"result":"PASS","production_authorized":False})
        receipt={"classification":"V3_ENTERPRISE_CONSOLE_COLD_RECEIVER" if enterprise else "V3_TECHNICAL_CONSOLE_COLD_RECEIVER","result":"PASS","source_sha":SOURCE,"producer_checkout_sha":PRODUCER,
          "producer_run":producer_run,"producer_daemon":DAEMON,"receiver_daemon":cold,"images":len(images),"containers":len(ids),"appliance_images_verified":sorted(appliances),"appliance_campaign_executed":False,
          "bom_sha256":BOM,"archive_sha256":ARCHIVE,"scrape_targets":5,"metric_comparisons":8,"sql_counts":expected,
          "temporal_ui_http_only":True,"gamma_http_only":True,"gamma_archive_signed_readback":True,"alertmanager_baseline_only":True,"product_build":False,
          "product_source_checkout":False,"business_campaign_executed":False,"signature_scope":"EPHEMERAL_LAB",
          "vulnerability_scan":"NOT_RUN","production_authorized":False}
        write(out/"receipt.json",receipt);print(json.dumps(receipt,sort_keys=True))
        if operator:
            keep_running=True
    finally:
        if not keep_running:
            try: run("stop",timeout=120)
            except Exception:
                if business or operator: raise
    if business:
        # The technical receipt remains unchanged. The business campaign gets a
        # fresh Compose project/volumes in this same verified daemon, not a new import.
        require(docker("info","--format","{{.ID}}")==cold,"receiver daemon changed")
        require(all(not docker("inspect","--format","{{.State.Running}}",v["container_id"])=="true" for v in ids.values()),"technical project still running")
        require(actual=={p.relative_to(bundle).as_posix():digest(p)[7:] for p in bundle.rglob("*")
                         if p.is_file() and p.name!="console-distribution-manifest.json"},"bundle changed")
        workspace=ROOT/"business-empty-workspace"
        workspace.mkdir(mode=0o700)
        campaign_env={**env,"V3_ROOT":str(ROOT),"V3_CONSOLE_BUSINESS":"1",
            "V3_PRODUCT_SOURCE_SHA":SOURCE,"V3_EXPECTED_CONSOLE_BOM":BOM,
            "V3_EXPECTED_CONSOLE_ARCHIVE":ARCHIVE,"V3_EXPECTED_CONSOLE_SUPPORT":doc["support_manifest_sha256"],
            "V3_EXPECTED_CONSOLE_DAEMON":cold,"V3_EXPECTED_CONSOLE_PRODUCER":PRODUCER,
            "V3_EXPECTED_CONSOLE_RUN":str(producer_run),"V3_EXPECTED_CONSOLE_RECEIPT":digest(out/"receipt.json"),
            "V3_CONSOLE_WORKSPACE":str(workspace),"EXPECTED_BOM_SHA":BOM,
            "V3_ENTERPRISE_CAMPAIGN_PROFILE":"unified-two"}
        business_state=ROOT/"enterprise-console-business"
        evidence_dir=out/"business"
        evidence_dir.mkdir(mode=0o700)
        try:
            subprocess.run(["bash",str(bundle/"enterprise_oci_campaign.sh")],cwd=bundle,
                           env=campaign_env,check=True,timeout=3600)
        except (subprocess.CalledProcessError,subprocess.TimeoutExpired):
            # Preserve the bounded diagnostic report without declaring qualification.
            partial=business_state/"enterprise-worker-report.json"
            if partial.is_file() and not partial.is_symlink() and partial.stat().st_size<=8388608:
                (evidence_dir/"partial-worker-report.json").write_bytes(partial.read_bytes())
            raise
        # The existing workflow uploads receiver-proof recursively. Preserve
        # exactly the receipts named by the business launcher and the bound PNGs.
        names={"enterprise-worker-report.json","enterprise-restart-report.json",
            "enterprise-gamma-captures/receipt.json","enterprise-owner-mounts.json",
            "enterprise-browser-mounts.json","enterprise-gamma-installed-image.json",
            "enterprise-gamma-installed-readback.json","enterprise-gamma-installed-db-hashes.json"}
        def evidence_bytes(name,limit=8388608):
            p=business_state/name
            require(p.resolve()==p and p.is_relative_to(business_state)
                    and p.is_file() and not p.is_symlink() and p.stat().st_size<=limit,"business evidence boundary")
            raw=p.read_bytes()
            require(0<len(raw)<=limit,"bounded business evidence")
            return raw
        status_bytes=evidence_bytes("enterprise-cold-runtime-status.json")
        status=json.loads(status_bytes)
        require(status["classification"]=="V3_ENTERPRISE_CONSOLE_BUSINESS_LAB" and status["result"]=="PASS"
                and status["source_sha"]==SOURCE and status["bom_sha256"]==BOM
                and status["archive_sha256"]==ARCHIVE and status["receiver_daemon"]==cold
                and status["cold_receiver_receipt_sha256"]==campaign_env["V3_EXPECTED_CONSOLE_RECEIPT"]
                and status["campaign_profile"]=="unified-two" and status["runtime_qualified"] is True
                and all(status[k] is False for k in ("production_authorized","l4_ready","source_checkout","product_build"))
                and set(status["proof_sha256"])==names,"business result identity")
        files={name:evidence_bytes(name) for name in sorted(names)}
        require(all(hashlib.sha256(raw).hexdigest()==status["proof_sha256"][name]
                    for name,raw in files.items()),"business receipt digest")
        browser=json.loads(files["enterprise-gamma-captures/receipt.json"])
        require(browser["campaign_profile"]=="unified-two" and browser["source_sha"]==SOURCE
                and browser["captures"]==24 and len(browser["cases"])==8,"business capture inventory")
        pngs={}
        for case in browser["cases"]:
            for frame in case["captures"]:
                name=frame["file"]
                require(pathlib.Path(name).name==name and name.endswith(".png") and name not in pngs,"capture name")
                raw=evidence_bytes("enterprise-gamma-captures/"+name,16*1024*1024)
                require(raw.startswith(b"\x89PNG\r\n\x1a\n") and hashlib.sha256(raw).hexdigest()==frame["sha256"],"capture identity")
                pngs[name]=raw
        require(len(pngs)==24 and set(pngs)=={p.name for p in (business_state/"enterprise-gamma-captures").glob("*.png")},"capture closure")
        files.update({"enterprise-gamma-captures/"+name:raw for name,raw in pngs.items()})
        for name,raw in files.items():
            dest=evidence_dir/name
            dest.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
            with dest.open("xb") as f: f.write(raw)
        # Write the final business verdict only after every named proof is retained.
        with (evidence_dir/"enterprise-cold-runtime-status.json").open("xb") as f: f.write(status_bytes)

if __name__=="__main__": main()
