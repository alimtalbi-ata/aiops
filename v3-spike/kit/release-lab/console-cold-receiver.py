"""Independent cold receiver for exact console producer 47424226909, no builds."""
import base64,hashlib,json,os,pathlib,re,secrets,subprocess,sys,time
from urllib.parse import urlencode,urlsplit
from urllib.request import build_opener,ProxyHandler,HTTPRedirectHandler,Request
from distribution_manifest import verify,CONSOLE_CLASSIFICATION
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

def startup_diagnostics(out, run, error):
    """Report only allow-listed state; never export Compose output or health logs."""
    raw=(error.stderr or b"").lower()
    signals={
        "healthcheck_failed": (b"is unhealthy", b"dependency failed to start"),
        "port_binding_failed": (b"address already in use", b"port is already allocated", b"failed to bind"),
        "disk_space": (b"no space left on device",),
        "network_setup_failed": (b"failed to create network", b"failed to set up container networking"),
        "mount_failed": (b"invalid mount config", b"error while creating mount"),
        "image_missing": (b"no such image",),
    }
    categories=sorted(kind for kind, patterns in signals.items() if any(p in raw for p in patterns))
    services={}
    for name in sorted(SERVICES):
        try:
            cid=run("ps","-a","-q",name,timeout=5).decode().strip()
            if not cid:
                services[name]={"state":"absent"}
                continue
            require(re.fullmatch(r"[a-f0-9]{64}",cid),"compose container id")
            state=json.loads(
                subprocess.check_output(["docker","inspect","--format","{{json .State}}",cid],
                                        timeout=5,stderr=subprocess.PIPE))
            status=state.get("Status")
            health=state.get("Health",{}).get("Status")
            services[name]={"state":status if status in {"created","running","restarting","removing","paused","exited","dead"} else "unknown",
                            "health":health if health in {"healthy","unhealthy","starting"} else None,
                            "exit_code":state["ExitCode"] if type(state.get("ExitCode")) is int else None,
                            "oom_killed":state.get("OOMKilled") is True}
        except (OSError,ValueError,TypeError,KeyError,AttributeError,RuntimeError,subprocess.SubprocessError):
            services[name]={"state":"unavailable"}
    result={"classification":"V3_COLD_STARTUP_DIAGNOSTICS","phase":"technical_compose_up",
            "result":"FAIL","categories":categories or ["unclassified"],"services":services}
    write(out/"cold-startup-failure.json",result)
    print(json.dumps(result,sort_keys=True),flush=True)

def main(*, allowed_ref="v3-spike/po-shared-runtime-20261204", on_started=None):
    require(os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted"
        and os.environ.get("GITHUB_REF_NAME")==allowed_ref and os.getuid()!=0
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
    signed=verify(auth/"manifest.json",auth/"manifest.sig",auth/"public.der",KEY,SOURCE,DAEMON,classification=CONSOLE_CLASSIFICATION)
    doc=signed["statement"]
    require(doc["bom_sha256"]==BOM and doc["archive_sha256"]==ARCHIVE,"exact tuple")
    require(digest(proof/"image-bom.json")==BOM and digest(bundle/"console-distribution-bom.json")==BOM,"BOM binding")
    require(digest(bundle/"console-distribution-manifest.json")==doc["support_manifest_sha256"]
            and digest(proof/"console-release-bind.py")==doc["support_verifier_sha256"]
            and digest(proof/"sbom/index.json")==doc["sbom_index_sha256"],"signed metadata")
    m=json.loads((bundle/"console-distribution-manifest.json").read_text())
    require(m["source_sha"]==SOURCE and m["producer_checkout_sha"]==PRODUCER and m["production_authorized"] is False,"source tuple")
    actual={p.relative_to(bundle).as_posix():digest(p)[7:] for p in bundle.rglob("*") if p.is_file() and p.name!="console-distribution-manifest.json"}
    require(actual==m["files"],"bundle closure")
    bom=read_bom((proof/"image-bom.json").read_bytes())
    require(set(bom["images"])==SERVICES and bom["classification"]=="DISPOSABLE_POC_CONSOLE_IMAGE_BOM" and bom["source_sha"]==SOURCE,"profile")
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
        except (subprocess.CalledProcessError,subprocess.TimeoutExpired) as error:
            startup_diagnostics(out,run,error)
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
                require(len(get(graf,"/api/dashboards/uid/aiops-v3-lab",headers)["dashboard"]["panels"])==7,"dashboard")
                require(not get(am,"/api/v2/alerts/groups"),"active alerts")
                require(b"<html" in get(ui,"/",parse=False).lower() or b"<!doctype html" in get(ui,"/",parse=False).lower(),"Temporal UI")
                require(bool(get(gamma,"/",parse=False)),"GAMMA")
                break
            except Exception:
                if i==59: raise
                time.sleep(2)
        require(counts()==expected,"SQL changed on consultation")
        receipt={"classification":"V3_TECHNICAL_CONSOLE_COLD_RECEIVER","result":"PASS","source_sha":SOURCE,"producer_checkout_sha":PRODUCER,
          "producer_run":47424226909,"producer_daemon":DAEMON,"receiver_daemon":cold,"images":len(images),"containers":len(ids),
          "bom_sha256":BOM,"archive_sha256":ARCHIVE,"scrape_targets":5,"metric_comparisons":8,"sql_counts":expected,
          "temporal_ui_http_only":True,"gamma_http_only":True,"alertmanager_baseline_only":True,"product_build":False,
          "product_source_checkout":False,"business_campaign_executed":False,"signature_scope":"EPHEMERAL_LAB",
          "vulnerability_scan":"NOT_RUN","production_authorized":False}
        write(out/"receipt.json",receipt);print(json.dumps(receipt,sort_keys=True))
        if on_started is not None:
            on_started(bundle, env, cold)
    finally:
        try: run("stop",timeout=120)
        except Exception: pass

if __name__=="__main__": main()
