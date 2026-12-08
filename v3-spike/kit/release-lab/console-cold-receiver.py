"""Independent cold receiver for exact console producer 47424226909, no builds."""
import base64,hashlib,json,os,pathlib,re,secrets,subprocess,sys,time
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


def main():
    # Keep the qualified historical tuple as the default. A successor must
    # supply all independently reviewed identities together, never infer them
    # from the archive that is about to be verified.
    global SOURCE, PRODUCER, KEY, DAEMON, BOM, ARCHIVE
    enterprise = len(sys.argv)>1 and sys.argv[1]=='--enterprise'
    if enterprise: sys.argv.pop(1)
    n8n=enterprise and len(sys.argv)>1 and sys.argv[1]=='--n8n'
    if n8n: sys.argv.pop(1)
    common_startup=enterprise and len(sys.argv)>1 and sys.argv[1]=='--common-startup'
    if common_startup: sys.argv.pop(1)
    offline_registry=enterprise and len(sys.argv)>1 and sys.argv[1]=='--offline-registry'
    if offline_registry: sys.argv.pop(1)
    require(not (common_startup and n8n), 'common startup must not replay intake')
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
    require(os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted"
        and os.environ.get("GITHUB_REF_NAME") in {"v3-spike/po-shared-runtime-20261204","qa/v3-console-demo-projection-20261206"} and os.getuid()!=0
        and os.environ["DOCKER_HOST"]==f"unix:///run/user/{os.getuid()}/docker.sock","isolated CI only")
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
        installed_support={"installed-measured-campaign-binding.py","same-runtime-measured-binding.py"}
        require(not (installed_support & set(actual)) or installed_support<=set(actual),"partial installed binding support")
        native_consoles="installed-console-campaign.sh" in actual
        require(not native_consoles or installed_support<=set(actual),"native console binding support missing")
    bom=read_bom((proof/"image-bom.json").read_bytes())
    require(set(bom["images"])==expected_images and bom["classification"]==("DISPOSABLE_POC_ENTERPRISE_CONSOLE_IMAGE_BOM" if enterprise else "DISPOSABLE_POC_CONSOLE_IMAGE_BOM") and bom["source_sha"]==SOURCE,"profile")
    write(out/"signature.json",signed)
    write(out/"sbom.json",verify_sbom(proof/"image-bom.json",proof/"sbom"))
    content=ROOT/"receiver-content"
    write(out/"unpack.json",unpack(ROOT/"receiver-archive"/"content.tar",content,ARCHIVE,BOM))
    require((content/"image-bom.json").read_bytes()==(proof/"image-bom.json").read_bytes(),"archive BOM")
    reg=doc["registry_reference"]
    require(re.fullmatch(r"docker\.io/library/registry@sha256:[a-f0-9]{64}",reg),"registry")
    if offline_registry:
        # All image references in the signed BOM are loopback registry references.
        # Verify the separately pinned bootstrap export before loading the only
        # image needed to initialize that registry.
        receiver=runpy.run_path(str(pathlib.Path(__file__).with_name("receive-registry-bootstrap.py")))
        local_tag=receiver["receive"](pathlib.Path(os.environ["RUNNER_TEMP"])/"registry-bootstrap",out/"registry-cold-load.json",reg)
    else:
        docker("pull","--platform","linux/amd64",reg)
        local_tag=reg
    docker("run","-d","--pull","never","--name","v3-console-cold-registry","-p","127.0.0.1:15080:5000",local_tag)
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
    # ZIP transport may lose permission bits. Restore only the four signed init SQL files.
    for n in ("001_schema.sql","004_operational_model.sql","008_event_idempotency.sql","poc-execution-receipts.sql"):
        (bundle/"sql"/n).chmod(0o644)
    env={k:v for k,v in os.environ.items() if not k.startswith(("COMPOSE_","V3_"))}
    env.update(V3_DB_PASSWORD=secrets.token_hex(24),V3_LAB_TOKEN=secrets.token_hex(32),V3_GRAFANA_PASSWORD=secrets.token_hex(32))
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
    try:
        try:
            run("up","-d","--no-build","--pull","never","--wait","--wait-timeout","300")
        except subprocess.CalledProcessError as exc:
            def scrub(value):
                for key in ("V3_DB_PASSWORD","V3_LAB_TOKEN","V3_GRAFANA_PASSWORD"):
                    value=value.replace(env[key],"[REDACTED]")
                return value[-8000:]
            diagnostics={"classification":"V3_ENTERPRISE_STARTUP_FAILURE_DIAGNOSTIC",
                         "result":"FAIL","returncode":exc.returncode,
                         "compose_stderr":scrub((exc.stderr or b"").decode("utf-8","replace")),
                         "services":{},"production_authorized":False}
            for service in sorted(SERVICES):
                try:
                    cid=run("ps","-aq",service,timeout=10).decode().strip()
                    if not cid: continue
                    row,=json.loads(docker("inspect",cid))
                    state=row["State"]
                    diagnostics["services"][service]={"status":state.get("Status"),"exit_code":state.get("ExitCode"),
                        "health":state.get("Health",{}).get("Status"),"error":scrub(state.get("Error",""))}
                except Exception:
                    diagnostics["services"][service]={"inspection_failed":True}
            write(out/"startup-failure.json",diagnostics)
            print(json.dumps(diagnostics,sort_keys=True),flush=True)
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
        write(out/"dashboard.json",{"classification":"SIGNED_DASHBOARD_QUERY_READBACK",
            "source_sha":SOURCE,"dashboard_sha256":digest(dashboard_path),
            "panels":len(expected_dashboard),"queries":sum(len(p["targets"]) for p in expected_dashboard.values()),
            "contract":actual_dashboard,"result":"PASS","production_authorized":False})
        receipt={"classification":"V3_ENTERPRISE_CONSOLE_COLD_RECEIVER" if enterprise else "V3_TECHNICAL_CONSOLE_COLD_RECEIVER","result":"PASS","source_sha":SOURCE,"producer_checkout_sha":PRODUCER,
          "producer_run":producer_run,"producer_daemon":DAEMON,"receiver_daemon":cold,"images":len(images),"containers":len(ids),"appliance_images_verified":sorted(appliances),"appliance_campaign_executed":False,
          "bom_sha256":BOM,"archive_sha256":ARCHIVE,"scrape_targets":5,"metric_comparisons":8,"sql_counts":expected,
          "temporal_ui_http_only":True,"gamma_http_only":True,"alertmanager_baseline_only":True,"product_build":False,
          "product_source_checkout":False,"business_campaign_executed":False,"signature_scope":"EPHEMERAL_LAB",
          "vulnerability_scan":"NOT_RUN","production_authorized":False}
        write(out/"receipt.json",receipt);print(json.dumps(receipt,sort_keys=True))
        if common_startup:
            require(not business,"common startup must not replay business")
            workspace=pathlib.Path(os.environ["GITHUB_WORKSPACE"]).resolve(strict=True)
            subprocess.run(["bash",str(workspace/"v3-spike/kit/release-lab/common-startup-ci.sh")],
                cwd=workspace,env={**env,"V3_ROOT":str(ROOT)},check=True,timeout=1200)
            require((pathlib.Path(os.environ["RUNNER_TEMP"])/"common-startup-proof/receipt.json").is_file(),"common startup receipt")
        if n8n:
            # Run only the existing intake recipe, after the signed base is live.
            workspace=pathlib.Path(os.environ["GITHUB_WORKSPACE"]).resolve(strict=True)
            companion=pathlib.Path(os.environ["RUNNER_TEMP"])/"n8n-companion"
            n8n_proof=pathlib.Path(os.environ["RUNNER_TEMP"])/"n8n-cold-proof"
            n8n_proof.mkdir(mode=0o700)
            subprocess.run(["python3",str(workspace/"v3-spike/kit/n8n/receive-companion.py"),
                str(companion),(pathlib.Path(os.environ["RUNNER_TEMP"])/"n8n-manifest.sha").read_text().strip(),
                str(n8n_proof/"receipt.json"),"--existing-enterprise"],check=True,env={**env,"V3_ROOT":str(ROOT)})
            subprocess.run(["bash",str(workspace/"v3-spike/kit/n8n/run-ci.sh")],
                cwd=workspace,env={**env,"V3_ROOT":str(ROOT),"V3_N8N_INSTALLED":"1",
                    "V3_CAPTURE_CONSOLES":os.environ.get("V3_CAPTURE_CONSOLES","0"),
                    "V3_N8N_ENRICHED":os.environ.get("V3_N8N_ENRICHED","0")},check=True,timeout=900)
            if os.environ.get("V3_CAPTURE_CONSOLES")=="1":
                capture=pathlib.Path(os.environ["RUNNER_TEMP"])/"n8n-proof/capture/receipt.json"
                require(capture.is_file() and not capture.is_symlink(),"requested n8n capture missing")
                postcheck=json.loads((capture.parent.parent/"ui-postcheck.json").read_text())
                require(postcheck["browser_result_qualified"] is True and postcheck["canonical_rows_unchanged"] is True,"n8n browser postcheck")

    finally:
        try: run("stop",timeout=120)
        except Exception:
            if business: raise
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
        if native_consoles:
            # The browser is a qualification tool on the host, not a product image.
            browser_env=ROOT/"native-console-browser"
            subprocess.run([sys.executable,"-m","venv",str(browser_env)],check=True,timeout=120)
            python=str(browser_env/"bin/python3")
            subprocess.run([python,"-m","pip","install","playwright==1.55.0"],check=True,timeout=240)
            subprocess.run([python,"-m","playwright","install","chromium"],check=True,timeout=420)
            campaign_env["PATH"]=str(browser_env/"bin")+os.pathsep+env["PATH"]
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
        installed_binding=installed_support<=set(actual)
        if installed_binding:
            names.add("enterprise-installed-measured-binding.json")
            require(status["installed_measured_binding_qualified"] is True,"installed binding required")
        else:
            require("installed_measured_binding_qualified" not in status,"unbound installed claim")
        if native_consoles:
            names.add("enterprise-installed-native-console-receipt.json")
            require(status["installed_native_console_convergence_qualified"] is True,"native console convergence required")
        else:
            require("installed_native_console_convergence_qualified" not in status,"unbound native console claim")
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
        if installed_binding:
            b=json.loads(files["enterprise-installed-measured-binding.json"])
            require(b["classification"]=="V3_INSTALLED_MEASURED_CAMPAIGN_BINDING" and b["result"]=="PASS"
                    and b["product_source_sha"]==SOURCE and b["qualification_checkout_sha"]==os.environ["GITHUB_SHA"]
                    and b["receiver_daemon"]==cold and b["bom_sha256"]==BOM and b["archive_sha256"]==ARCHIVE
                    and b["cold_receiver_receipt_sha256"]==campaign_env["V3_EXPECTED_CONSOLE_RECEIPT"]
                    and b["support_manifest_sha256"]==doc["support_manifest_sha256"]
                    and b["campaign_profile"]=="unified-two" and b["compose_project"]=="v3-enterprise-cold-runtime"
                    and b["runtime_attested_at_export"] is True and b["console_integration_qualified"] is False
                    and b["production_authorized"] is False,"installed binding receipt identity")
            def canonical_digest(value):
                return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode("ascii")).hexdigest()
            bound=b["binding"]
            restart=json.loads(files["enterprise-restart-report.json"])
            require(b["binding_sha256"]==canonical_digest(bound)
                    and bound["source_sha"]==SOURCE and bound["campaign_profile"]=="unified-two"
                    and bound["report_sha256"]==canonical_digest(json.loads(files["enterprise-worker-report.json"]))
                    and bound["restart_sha256"]==canonical_digest(restart)
                    and bound["service_ids"]=={k:v["id"] for k,v in restart["services"]["after"].items()},
                    "installed binding proof closure")
        if native_consoles:
            native=json.loads(files["enterprise-installed-native-console-receipt.json"])
            require(native["classification"]=="V3_INSTALLED_MEASURED_NATIVE_CONSOLE_CONVERGENCE" and native["result"]=="PASS"
                    and native["product_source_sha"]==SOURCE and native["qualification_checkout_sha"]==os.environ["GITHUB_SHA"]
                    and native["installed_binding_sha256"]==canonical_digest(b)
                    and native["service_ids"]==b["binding"]["service_ids"]
                    and set(native["run_ids"])=={c["run_id"] for c in b["binding"]["cases"]}
                    and native["evidence_count"]==14 and native["canonical_tables_unchanged"]==6
                    and native["historical_dossiers_only"] is True and native["production_authorized"] is False,
                    "native console convergence receipt")
            native_names={"glpi-proof/historical-dossiers.json","glpi-proof/historical-receipt.json",
                          "mm-proof/historical-receipt.json","glpi-proof/historical-capture/receipt.json",
                          "mm-proof/capture/receipt.json"}
            require(set(native["proof_sha256"])==native_names,"native console proof inventory")
            native_files={name:evidence_bytes(name) for name in sorted(native_names)}
            require(all(hashlib.sha256(raw).hexdigest()==native["proof_sha256"][name]
                        for name,raw in native_files.items()),"native proof digest")
            # Preserve the raw comparisons as well as the aggregate PASS. These
            # are read-only qualification exports, not a fresh runtime attestation.
            dossier_raw=native_files["glpi-proof/historical-dossiers.json"]
            dossier=json.loads(dossier_raw)
            g=json.loads(native_files["glpi-proof/historical-receipt.json"])
            m=json.loads(native_files["mm-proof/historical-receipt.json"])
            keys=("report_sha256","restart_sha256","binding_sha256","service_ids",
                  "installed_binding_sha256","qualification_checkout_sha","receiver_daemon",
                  "cold_receiver_receipt_sha256","bom_sha256","archive_sha256","support_manifest_sha256","compose_project")
            require(all(g[k]==m[k]==dossier[k] for k in keys)
                    and g["source_sha"]==m["source_sha"]==os.environ["GITHUB_SHA"]
                    and g["historical_source_sha"]==m["historical_source_sha"]==SOURCE
                    and g["same_campaign_runtime_verified"] is m["same_campaign_runtime_verified"] is True
                    and m["execution_submitted"] is False
                    and all(x["production_authorized"] is False for x in (g,m,dossier)),
                    "native readback provenance")
            def case_index(rows):
                require(len(rows)==2 and len({r["run_id"] for r in rows})==2,"native case inventory")
                return {r["run_id"]:(r["incident_id"],r["comparison_run_id"],r["verdict"],r["text_sha256"],
                    {e["evidence_id"]:e["payload_hash"] for e in r["evidence"]}) for r in rows}
            require(case_index(g["tickets"])==case_index(m["cases"])==case_index(dossier["cases"]),
                    "native readback identity")
            require({(r["run_id"],r["incident_id"],r["comparison_run_id"],r["verdict"]) for r in dossier["cases"]}
                    =={(r["run_id"],r["incident_id"],r["comparison_run_id"],r["verdict"]) for r in b["binding"]["cases"]},
                    "native readback versus installed binding")
            for name in ("glpi-proof/historical-after-dossiers.json","mm-proof/historical-dossiers.json",
                         "mm-proof/historical-after-dossiers.json"):
                raw=evidence_bytes(name)
                require(json.loads(raw)==dossier,"native dossier changed")
                native_files[name]=raw
            raw=evidence_bytes("glpi-proof/historical-after.json")
            require(json.loads(raw)==g,"GLPI ticket readback changed")
            native_files["glpi-proof/historical-after.json"]=raw
            snapshots={}
            for app in ("glpi","mm"):
                for phase in ("before","after"):
                    name=app+"-proof/canonical-"+phase+".txt"
                    raw=evidence_bytes(name,4096)
                    require(len(raw.splitlines())==6 and all(re.fullmatch(rb"[0-9]+\|[a-f0-9]{32}",line)
                                for line in raw.splitlines()),"canonical SQL snapshot format")
                    snapshots[name]=raw
            require(len(set(snapshots.values()))==1,"canonical tables changed between consoles")
            native_files.update(snapshots)
            gc=json.loads(native_files["glpi-proof/historical-capture/receipt.json"])
            mc=json.loads(native_files["mm-proof/capture/receipt.json"])
            require(gc["result"]==mc["result"]=="PASS" and gc["viewport"]==mc["viewport"]==[1920,1080]
                    and gc["business_writes_forwarded"]==0 and mc["native_commands_forwarded"]==0,
                    "native browser receipt")
            expected_glpi={"glpi-history-"+rid+".png" for rid in native["run_ids"]}
            require(set(gc["captures"])==expected_glpi,"GLPI capture inventory")
            mm_frames={frame["file"]:frame["sha256"] for frame in mc["dossier_captures"]}
            require(len(mm_frames)==len(mc["dossier_captures"])==2 and set(mm_frames)=={"mattermost-"+rid+".png" for rid in native["run_ids"]},"Mattermost capture inventory")
            mm_frames["mattermost-historical-channel.png"]=mc["capture_sha256"]
            for directory,frames in (("glpi-proof/historical-capture",gc["captures"]),("mm-proof/capture",mm_frames)):
                require(set(frames)=={p.name for p in (business_state/directory).glob("*.png")},"native capture closure")
                for name,sha in frames.items():
                    raw=evidence_bytes(directory+"/"+name,16*1024*1024)
                    require(raw.startswith(bytes.fromhex("89504e470d0a1a0a")) and raw[16:24]==bytes.fromhex("0000078000000438")
                            and hashlib.sha256(raw).hexdigest()==sha,"native PNG identity")
                    native_files[directory+"/"+name]=raw
            files.update(native_files)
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
        # Comparative frames have a separate inventory in the already bound browser receipt.
        media=browser.get("comparative_media",[])
        require(browser.get("comparative_media_directory")=="comparative"
                and isinstance(media,list) and len(media)==2,"comparative capture inventory")
        comparative={}
        for frame in media:
            name=frame["file"]
            require(name in {"gamma-persisted-comparison-1920x1080.png",
                             "gamma-persisted-diagnostics-1920x1080.png"}
                    and name not in comparative,"comparative capture name")
            raw=evidence_bytes("enterprise-gamma-captures/comparative/"+name,16*1024*1024)
            require(raw.startswith(b"\x89PNG\r\n\x1a\n")
                    and hashlib.sha256(raw).hexdigest()==frame["sha256"],"comparative capture identity")
            comparative[name]=raw
        require(set(comparative)=={p.name for p in (business_state/"enterprise-gamma-captures/comparative").glob("*.png")},"comparative capture closure")
        files.update({"enterprise-gamma-captures/comparative/"+name:raw for name,raw in comparative.items()})
        for name,raw in files.items():
            dest=evidence_dir/name
            dest.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
            with dest.open("xb") as f: f.write(raw)
        # Write the final business verdict only after every named proof is retained.
        with (evidence_dir/"enterprise-cold-runtime-status.json").open("xb") as f: f.write(status_bytes)

if __name__=="__main__": main()
