"""Reuse the previously qualified technical console startup after full cold OCI restore.
New full profile qualification only. No campaign, source build or external action.
"""
import argparse,base64,hashlib,importlib,json,os,pathlib,re,secrets,subprocess,time
from urllib.parse import urlencode,urlsplit
from urllib.request import build_opener,ProxyHandler,HTTPRedirectHandler,Request
from oci_transport import require
cold_module=importlib.import_module("full-enterprise-cold-oci")
business_module=importlib.import_module("full-enterprise-business-startup")
ROOT=cold_module.ROOT
SOURCE=cold_module.SOURCE
SERVICES=business_module.BASE_ROLES
SCRAPE_JOBS=frozenset(('v3-core','v3-twin','v3-evidence','v3-policy','v3-worker'))
docker=cold_module.docker
write=cold_module.write

def digest(p):
    require(p.is_file() and not p.is_symlink(),"regular file required")
    with p.open("rb") as f: return "sha256:"+hashlib.file_digest(f,"sha256").hexdigest()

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

def scrape_diagnostics(rows):
    """Fixed role names and error categories only; no target URLs or raw error text."""
    result={name:{"count":0,"health":"MISSING","error":"NONE"} for name in sorted(SCRAPE_JOBS)}
    foreign=0
    for row in rows:
        if not isinstance(row,dict) or not isinstance(row.get("labels"),dict):
            foreign+=1;continue
        job=row["labels"].get("job")
        if not isinstance(job,str) or job not in result:
            foreign+=1;continue
        item=result[job]
        item["count"]+=1
        if item["count"]!=1:
            item.update(health="AMBIGUOUS",error="DUPLICATE");continue
        health=row.get("health")
        error=row.get("lastError","")
        error=error.lower() if isinstance(error,str) else "unknown"
        item["health"]=health.upper() if health in ("up","down","unknown") else "UNKNOWN"
        if not error: category="NONE"
        elif "content-type" in error or "content type" in error or "text format" in error or "parse" in error: category="EXPOSITION_FORMAT"
        elif re.search(r"(?<![0-9])(?:401|403|404|429|500|502|503|504)(?![0-9])",error):
            category="HTTP_"+re.search(r"(?<![0-9])(?:401|403|404|429|500|502|503|504)(?![0-9])",error).group()
        elif "timeout" in error or "deadline" in error: category="TIMEOUT"
        elif "connection refused" in error or "no such host" in error or "network is unreachable" in error: category="CONNECTIVITY"
        else: category="OTHER"
        item["error"]=category
    return {"targets":result,"foreign_or_malformed_count":foreign}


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


def main(args, *, demo_lab_callback=None):
    os.umask(0o077)
    require(os.getenv("GITHUB_ACTIONS")=="true" and os.getenv("RUNNER_ENVIRONMENT")=="github-hosted"
            and os.getenv("GITHUB_REF_NAME")==cold_module.BRANCH and os.getuid()!=0
            and os.getenv("DOCKER_HOST")==f"unix:///run/user/{os.getuid()}/docker.sock","isolated CI only")
    require(ROOT.resolve()==ROOT and ROOT.stat().st_uid==os.getuid() and ROOT.stat().st_mode & 0o777==0o700,"private receiver root")
    require("name=rootless" in docker("info","--format","{{json .SecurityOptions}}")
            and docker("info","--format","{{.DockerRootDir}}")==str(ROOT/"docker-data"),"wrong daemon")
    signed,_,bom,_=cold_module.admit(ROOT,args)
    bundle=ROOT/"receiver-inbox/bundle"
    out=ROOT/"full-receiver-proof"
    images=json.loads((out/"cold-images.json").read_bytes())
    proof=json.loads((out/"receipt.json").read_bytes())
    cold=docker("info","--format","{{.ID}}")
    producer_run=cold_module.PRODUCER_RUN
    require(proof["classification"]=="V3_FULL_ENTERPRISE_COLD_OCI_READBACK_ONLY" and proof["result"]=="PASS"
            and proof["source_sha"]==SOURCE and proof["producer_run"]==producer_run
            and proof["producer_daemon"]==args.producer_daemon and proof["receiver_daemon"]==cold
            and proof["bom_sha256"]==args.bom_sha and proof["archive_sha256"]==args.archive_sha
            and set(images)==set(bom["images"]),"cold receipt mismatch")
    require(not docker("container","ls","-aq") and not docker("volume","ls","-q"),"fresh application environment")
    for role,row in images.items():
        require(row["reference"]==bom["images"][role]["reference"] and row["config_digest"]==bom["images"][role]["config_digest"],"foreign cold image")
        info,=json.loads(docker("image","inspect",row["reference"]))
        require(info["Id"]==row["engine_image_id"] and row["reference"] in info["RepoDigests"],"local identity changed")
    actual=json.loads((bundle/"console-distribution-manifest.json").read_bytes())["files"]
    # Admit the existing appliances without launching or rebuilding them.
    from oci_transport import ENTERPRISE_CONSOLE_SERVICES, BUSINESS_SERVICES
    appliances=ENTERPRISE_CONSOLE_SERVICES-SERVICES
    require(appliances=={"e17-target","capacity-client","enterprise-owner","enterprise-browser"}
            and set(images)==SERVICES|appliances|BUSINESS_SERVICES,"appliance closure")
    recipes=("enterprise_oci_campaign.sh","compose.enterprise-proxy-lab.yml","compose.gamma-history-lab.yml")
    for name in recipes:
        require(name in actual and digest(bundle/name)[7:]==actual[name],"signed appliance recipe")
    write(out/"appliance-admission.json",{
        "classification":"FULL_ENTERPRISE_APPLIANCE_ADMISSION_ONLY",
        "source_sha":SOURCE,"producer_run":producer_run,"receiver_daemon":cold,
        "bom_sha256":args.bom_sha,"appliances":{k:images[k] for k in sorted(appliances)},
        "recipes":{k:actual[k] for k in recipes},"result":"PASS",
        "appliance_campaign_executed":False,"production_authorized":False})
    from full_enterprise_campaign_inventory import campaign_inventory
    inventory=campaign_inventory(bom,images,proof,json.loads((out/"appliance-admission.json").read_bytes()),
                                 SOURCE,producer_run,cold,args.bom_sha)
    write(out/"campaign-inventory.json",inventory)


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
    # The verified ZIP extractor creates directories mode 0700. Rootless
    # PostgreSQL accesses its read-only SQL bind as a remapped non-root UID;
    # readable files alone are insufficient without directory search bits.
    # Open only the three signed bind-input subdirectories, not the receiver
    # root, credential files, archives, or arbitrary bundle contents.
    for subdir in ("sql", "multiconsole", "observability"):
        d=bundle/subdir
        require(d.is_dir() and not d.is_symlink() and d.parent==bundle,
                "signed bind directory")
        d.chmod(0o755)
    # PostgreSQL entrypoint scans the whole mounted initdb directory, not
    # just the four scripts consumed by the application. Verify each signed
    # regular SQL file before making it readable to the remapped UID.
    for p in (bundle/"sql").iterdir():
        if p.is_file():
            n=p.relative_to(bundle).as_posix()
            require(not p.is_symlink() and n in actual and digest(p)[7:]==actual[n],
                    "signed SQL initdb input")
            p.chmod(0o644)
    # Explicit alternate path: same admission, before any application startup.
    if os.getenv("V3_FULL_CAMPAIGN_EXECUTE")=="1":
        from full_enterprise_campaign_execute import execute
        status=execute(ROOT,profile=os.environ["V3_ENTERPRISE_CAMPAIGN_PROFILE"],
                       admission=json.loads((out/"appliance-admission.json").read_bytes()),
                       inventory=inventory,receipt=proof)
        write(out/"appliance-campaign-status.json",status)
        return
    env={k:v for k,v in os.environ.items() if not k.startswith(("COMPOSE_","V3_"))}
    env.update(business_module.technical_credentials())
    for k in ("V3_DB_PASSWORD","V3_LAB_TOKEN","V3_GRAFANA_PASSWORD"): print("::add-mask::"+env[k],flush=True)
    compose=["docker","compose","--project-name","v3-full-technical-ci","-f",str(bundle/"compose.yml"),"-f",str(bundle/"compose.consoles.yml")]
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
            require(set(row["NetworkSettings"]["Networks"])=={"v3-full-technical-ci_"+k for k in cfg["services"][n]["networks"]},"runtime networks")
            health=row["State"].get("Health",{}).get("Status")
            require(n in ("temporal-ui","prometheus","grafana","alertmanager") or health=="healthy","base health")
            ids[n]={"container_id":row["Id"],"image_id":row["Image"],"health":health}
        write(out/"containers.json",ids)
        def endpoint(n,p):
            addr=run("port",n,str(p)).decode().strip()
            require(re.fullmatch(r"127\.0\.0\.1:[0-9]+",addr),"actual port")
            return "http://"+addr
        retained=os.getenv("V3_FULL_RETAINED_DOSSIER","0")
        require(retained in ("0","1"),"explicit retained diagnosis mode")
        if retained=="1":
            require(SOURCE=="b812ad4b412b55571aadc262c4fdd3e6d490e252"
                    and os.getenv("V3_FULL_INSTALLED_N8N_INTAKE")=="1"
                    and os.getenv("V3_FULL_INSTALLED_GLPI_TICKET")=="1","exact retained candidate")
        # Extra topology is exclusive to the explicitly scoped historical Demo receiver.
        if demo_lab_callback is not None:
            from demo_native_evidence import scope as require_demo_scope
            require_demo_scope(endpoint("gamma",18080),SOURCE,producer_run)
        seeds=("poc-seed.sql","poc-seed-expanded.sql","poc-seed-datacenter.sql") if retained=="1" or demo_lab_callback is not None else ("poc-seed.sql",)
        for name in seeds:
            p=bundle/"sql"/name
            require(digest(p)[7:]==actual["sql/"+name],"signed seed identity")
            run("exec","-T","postgres","psql","-v","ON_ERROR_STOP=1","-U","aiops","-d","aiops",stdin=p.read_bytes())
        def sql(query):
            return json.loads(run("exec","-T","postgres","psql","-v","ON_ERROR_STOP=1","-U","aiops","-d","aiops","-Atc",query))
        def counts():
            return sql("select json_build_object('aiops_runs_total',count(*),'aiops_runs_running',count(*) filter(where status='RUNNING'),'aiops_runs_blocked',count(*) filter(where status='BLOCKED'),'aiops_runs_resolved',count(*) filter(where status='RESOLVED')) from aiops.runs")
        expected=counts()
        dashboard_path=bundle/"observability/grafana-dashboard.json"
        expected_dashboard=dashboard_contract(json.loads(dashboard_path.read_text()))
        prom=endpoint("prometheus",9090);graf=endpoint("grafana",3000)
        am=endpoint("alertmanager",9093);ui=endpoint("temporal-ui",8080);gamma=endpoint("gamma",18080)
        headers={"Authorization":"Basic "+base64.b64encode(("admin:"+env["V3_GRAFANA_PASSWORD"]).encode()).decode()}
        for i in range(60):
            phase="SCRAPE_TARGETS"
            targets=[]
            try:
                targets=get(prom,"/api/v1/targets")["data"]["activeTargets"]
                require(len(targets)==5 and {x["labels"]["job"] for x in targets}==SCRAPE_JOBS and all(x["health"]=="up" for x in targets),"scrapes")
                phase="CORE_SQL_METRIC_COMPARISON"
                for name,val in expected.items():
                    q="?"+urlencode({"query":name+'{job="v3-core"}'})
                    for origin,prefix,h in ((prom,"/api/v1/query",None),(graf,"/api/datasources/proxy/uid/v3-lab-prometheus/api/v1/query",headers)):
                        series=get(origin,prefix+q,h)["data"]["result"]
                        require(len(series)==1 and float(series[0]["value"][1])==val,"metric "+name)
                phase="GRAFANA_DASHBOARD"
                actual_dashboard=dashboard_contract(get(graf,"/api/dashboards/uid/aiops-v3-lab",headers)["dashboard"])
                require(actual_dashboard==expected_dashboard,"dashboard signed panel/query mismatch")
                phase="ALERTMANAGER_BASELINE"
                require(not get(am,"/api/v2/alerts/groups"),"active alerts")
                phase="TEMPORAL_UI"
                require(b"<html" in get(ui,"/",parse=False).lower() or b"<!doctype html" in get(ui,"/",parse=False).lower(),"Temporal UI")
                phase="GAMMA_HTTP"
                require(bool(get(gamma,"/",parse=False)),"GAMMA")
                break
            except Exception:
                if i==59:
                    write(out/"console-check-failure.json",{"classification":"V3_COLD_CONSOLE_CHECK_FAILURE_ONLY",
                        "source_sha":SOURCE,"producer_run":producer_run,"receiver_daemon":cold,
                        "phase":phase,"scrapes":scrape_diagnostics(targets if isinstance(targets,list) else []),
                        "production_authorized":False,"runtime_qualified":False})
                    raise
                time.sleep(2)
        # Read-only discovery from the actual signed GAMMA container, not source fixtures.
        if SOURCE in ("19b752ae6429ca9b847b78ce6b30865d3e87e235", "e4e006cff5cd36828135a31c550b767aaad444d3"):
            discovery=get(gamma,"/api/v1/enterprise-discovery")
            items=discovery["items"]
            links=discovery["scenario_links_by_campaign"]
            require(discovery["schema"]=="enterprise-discovery/v1" and discovery["inventory_authority"] is False
                    and len(items)==72 and len({r["incident_type"] for r in items})==72,"discovery inventory")
            require(set(links)=={"ENTERPRISE_EXPANDED_V2","ENTERPRISE_DATACENTER_V3"}
                    and len(links["ENTERPRISE_EXPANDED_V2"])==16 and len(links["ENTERPRISE_DATACENTER_V3"])==8,"campaign inventory")
            scenarios=[r for rows in links.values() for r in rows]
            require(len({r["scenario_id"] for r in scenarios})==24
                    and all(r["incident_type"] in {i["incident_type"] for i in items}
                            and r["classification"]=="MODEL_GENERATED" for r in scenarios),"scenario identity")
            require(all(r["action_authorized"] is False and r["production_authorized"] is False
                        and r["operational_decision"]=="DENY" for r in items+scenarios),"discovery authority")
            require(discovery["coverage"]["runtime_qualification_attested"] is False,"discovery scope")
            require(counts()==expected,"discovery changed Run counts")
            write(out/"multidomain-discovery.json",{"classification":"SIGNED_GAMMA_DISCOVERY_READBACK_ONLY",
                "source_sha":SOURCE,"producer_run":producer_run,"receiver_daemon":cold,
                "reference_types":72,"modeled_scenarios":24,"campaigns":links,
                "result":"PASS","production_authorized":False,"business_campaign_executed":False})
        require(counts()==expected,"SQL changed on consultation")
        write(out/"dashboard.json",{"classification":"SIGNED_DASHBOARD_QUERY_READBACK",
            "source_sha":SOURCE,"dashboard_sha256":digest(dashboard_path),
            "panels":len(expected_dashboard),"queries":sum(len(p["targets"]) for p in expected_dashboard.values()),
            "contract":actual_dashboard,"result":"PASS","production_authorized":False})
        write(out/"technical-startup.json",{"classification":"V3_FULL_ENTERPRISE_TECHNICAL_STARTUP_ONLY","result":"PASS",
            "source_sha":SOURCE,"receiver_daemon":cold,"bom_sha256":args.bom_sha,
            "containers":len(ids),"scrape_targets":5,"metric_comparisons":8,
            "gamma_http_only":True,"temporal_ui_http_only":True,"production_authorized":False})
        intake_mode=os.getenv("V3_FULL_INSTALLED_N8N_INTAKE","0")
        require(intake_mode in ("0","1"),"explicit intake mode")
        with business_module.business_services(args,"v3-full-technical-ci",env,intake_probe=intake_mode=="1") as result:
            after=dict(expected)
            if intake_mode=="1": after["aiops_runs_total"]+=1
            require(len(result)==6 and counts()==after,"unexpected run baseline delta")
            if intake_mode=="1":
                intake_path=out/"n8n-installed-intake.json"
                intake=json.loads(intake_path.read_bytes())
                require(intake["source_sha"]==SOURCE and intake["receiver_daemon"]==cold
                        and intake["bom_sha256"]==args.bom_sha and intake["archive_sha256"]==args.archive_sha
                        and intake["result"]=="PASS","intake receipt identity")
                # Prometheus scrape and Grafana proxy must both observe the actual SQL delta.
                for i in range(60):
                    measured={}
                    try:
                        for name,val in after.items():
                            q="?"+urlencode({"query":name+'{job="v3-core"}'})
                            values={}
                            for role,origin,prefix,h in (("prometheus",prom,"/api/v1/query",None),
                                    ("grafana",graf,"/api/datasources/proxy/uid/v3-lab-prometheus/api/v1/query",headers)):
                                series=get(origin,prefix+q,h)["data"]["result"]
                                require(len(series)==1 and float(series[0]["value"][1])==val,"intake metric "+name)
                                values[role]=float(series[0]["value"][1])
                            measured[name]=values
                        break
                    except Exception:
                        if i==59: raise
                        time.sleep(2)
                require(counts()==after,"SQL changed after intake")
                write(out/"n8n-installed-observability.json",{
                    "classification":"V3_FULL_ENTERPRISE_INSTALLED_INTAKE_METRIC_READBACK_ONLY",
                    "result":"PASS","source_sha":SOURCE,"receiver_daemon":cold,"bom_sha256":args.bom_sha,
                    "archive_sha256":args.archive_sha,"intake_receipt_sha256":digest(intake_path),
                    "run_id":intake["canonical"]["run_id"],"incident_id":intake["canonical"]["incident_id"],
                    "sql_before":expected,"sql_after":after,"metrics":measured,"metric_comparisons":8,
                    "aggregation_only":True,"action_authorized":False,"production_authorized":False})
            if retained=="1":
                module=importlib.import_module("full-enterprise-retained-dossier")
                gamma_cid,dossier=module.run_once(bundle,out,images,env,intake,SOURCE)
                require(counts()==after and dossier["run_id"]==intake["canonical"]["run_id"],
                        "diagnosis changed run inventory")
                ticket=json.loads((out/"glpi-installed-ticket.json").read_bytes())
                require(ticket["run_id"]==dossier["run_id"] and ticket["incident_id"]==dossier["incident_id"]
                        and ticket["source_sha"]==SOURCE and ticket["receiver_daemon"]==cold
                        and ticket["bom_sha256"]==args.bom_sha and ticket["archive_sha256"]==args.archive_sha
                        and ticket["intake_receipt_sha256"]==digest(intake_path),"foreign native GLPI ticket")
                try:
                    glpi_capture=importlib.import_module("full-enterprise-retained-glpi-browser")
                    glpi_capture.capture(result["glpi"],images,out,ticket,dossier["run_id"])
                except (ValueError,RuntimeError,AssertionError,subprocess.SubprocessError,OSError) as exc:
                    write(out/"glpi-retained-capture-failure.json",{
                        "result":"FAIL","source_sha":SOURCE,"run_id":dossier["run_id"],
                        "ticket_id":ticket["ticket_id"],"error_type":type(exc).__name__,"production_authorized":False})
                    print("Native GLPI capture not qualified; retained dossier evidence preserved",flush=True)
                metric_counts=sql("select json_build_object('aiops_runs_total',(select count(*) from aiops.runs),'aiops_twin_nodes',(select count(*) from aiops.twin_nodes),'aiops_evidence_total',(select count(*) from aiops.evidence))")
                try:
                    capture_module=importlib.import_module("full-enterprise-retained-observability")
                    capture_module.capture(ids["grafana"]["container_id"],images,env,out,dossier["run_id"],metric_counts)
                except (ValueError,RuntimeError,AssertionError,subprocess.SubprocessError,OSError) as exc:
                    # Preserve the business verdict; report capture failure separately.
                    write(out/"grafana-retained-capture-failure.json",{
                        "result":"FAIL","source_sha":SOURCE,"run_id":dossier["run_id"],
                        "error_type":type(exc).__name__,"production_authorized":False})
                    print("Native Grafana capture not qualified; retained dossier evidence preserved",flush=True)
            write(out/"combined-startup.json",{"classification":"V3_FULL_ENTERPRISE_COMBINED_STARTUP_ONLY",
                "result":"PASS","source_sha":SOURCE,"producer_run":producer_run,"receiver_daemon":cold,
                "bom_sha256":args.bom_sha,"archive_sha256":args.archive_sha,
                "technical_services":len(ids),"business_services":len(result),"containers":len(ids)+len(result),
                "mattermost_callback":"NOT_STARTED_UNBOUND","n8n_intake_executed":intake_mode=="1","business_campaign_executed":False,"retained_dossier_readback":retained=="1",
                "runtime_qualified":False,"cold_install_qualified":False,"production_authorized":False})
            if demo_lab_callback is not None:
                require(os.environ.get("GITHUB_ACTIONS") == "true"
                        and os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted"
                        and os.environ.get("GITHUB_REF_NAME") == "feat/v3-demo-lab-oci-addon-20261220",
                        "Demo callback restricted to dedicated hosted LAB")
                from demo_native_evidence import publish_campaign, readback_campaign
                demo_evidence = publish_campaign(gamma, SOURCE, producer_run)
                discovery_before = get(gamma, "/api/v1/enterprise-discovery")
                counts_before = counts()
                def evidence_snapshot():
                    # Bounded deterministic readback; never export payloads.
                    return sql("select json_build_object('count',count(*),'sample',"
                               "(select coalesce(json_agg(row_hash order by row_hash),'[]'::json) "
                               "from (select md5(to_jsonb(e)::text) as row_hash "
                               "from aiops.evidence e order by md5(to_jsonb(e)::text) limit 128) s)) "
                               "from aiops.evidence")
                evidence_before = evidence_snapshot()
                demo_lab_callback()
                readback_campaign(gamma, SOURCE, producer_run, demo_evidence)
                require(evidence_snapshot() == evidence_before,
                        "Existing Evidence inventory or sampled rows changed during Demo lifecycle")
                require(bool(get(gamma, "/", parse=False)), "GAMMA unavailable after Demo removal")
                require(get(gamma, "/api/v1/enterprise-discovery") == discovery_before,
                        "GAMMA discovery changed after Demo removal")
                require(counts() == counts_before, "Enterprise inventory changed during resource-only Demo lifecycle")
                write(out/"demo-native-evidence-continuity.json", {
                    "classification":"LAB_MODELED_NATIVE_EVIDENCE_CONTINUITY",
                    "result":"PASS", "source_sha":SOURCE, "producer_run":producer_run,
                    "receiver_sha":os.environ["GITHUB_SHA"], "receiver_daemon":cold,
                    "campaign":"ENTERPRISE_DATACENTER_V3", "scenarios":demo_evidence,
                    "distinct_runs":8, "distinct_incidents":8, "distinct_evidence":32,
                    "physical_recovery_qualified":False, "production_authorized":False})
                write(out/"demo-enterprise-continuity.json", {
                    "classification":"LAB_ENTERPRISE_DISCOVERY_AND_INVENTORY_CONTINUITY_ONLY",
                    "result":"PASS", "source_sha":SOURCE, "producer_run":producer_run,
                    "receiver_daemon":cold, "gamma_http_readback":True,
                    "discovery_unchanged":True, "inventory_unchanged":True,
                    "existing_evidence_count":evidence_before["count"],
                    "existing_evidence_sample_rows":len(evidence_before["sample"]),
                    "existing_evidence_sample_unchanged":True,
                    "evidence_payload_persistence_qualified":False, "production_authorized":False})
            if os.environ.get("GITHUB_REF_NAME") in ("qa/v3-central-e4e006c-845-20261220", "qa/v3-d-e4e006c-845-restart-20261220", "qa/v3-d-e4e006c-845-pg-restore-20261220"):
                require(intake_mode == retained == "0", "separate incident required")
                from installed_latency_845 import exercise
                exercise(gamma, counts, out, SOURCE, producer_run)
                if os.environ["GITHUB_REF_NAME"] in ("qa/v3-d-e4e006c-845-restart-20261220", "qa/v3-d-e4e006c-845-pg-restore-20261220"):
                    from d_845_restart import qualify
                    qualify(run, docker, ids, endpoint, counts, get, out)
                    if os.environ["GITHUB_REF_NAME"] == "qa/v3-d-e4e006c-845-pg-restore-20261220":
                        from d_845_restore import prove_restore
                        prove_restore(run, ids, images, out)
    finally:
        run("stop",timeout=120)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("key_sha","producer_daemon","bom_sha","archive_sha"): p.add_argument(name)
    main(p.parse_args())
