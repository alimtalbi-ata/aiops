"""Private observability companion for the existing named E17 runtime.

Render only: no Docker operations, no synthetic metrics and no change to the
qualified nine-image base. Reuse the repository's existing scrape/dashboard
definitions. The caller must admit immutable images and the live network.
"""
import json
import time
from contextlib import contextmanager
from pathlib import Path
import re
import yaml

from named_e17_native_readback import require, digest

KIT=Path(__file__).resolve().parent.parent
JOBS={"v3-core":"core:810","v3-twin":"twin:811","v3-evidence":"evidence:812",
      "v3-policy":"policy:813","v3-worker":"worker:815"}
NETWORK="v3-e17-named-installed-ci_backend"


def signed_assets(bundle, support_sha):
    from runtime_payload import sha, read_regular, safe_path, safe_root, json_unique
    safe_root(bundle)
    raw=read_regular(safe_path(bundle,"console-distribution-manifest.json"))
    require(sha(raw)==support_sha,"foreign signed support manifest")
    manifest=json_unique(raw)
    require(manifest["classification"]=="V3_FULL_ENTERPRISE_BUNDLE_CONTENT"
            and manifest["production_authorized"] is False,"signed support scope")
    result={}
    for name in ("multiconsole/alert-prometheus.yml","observability/grafana-datasource.yml",
                 "observability/grafana-provider.yml","observability/grafana-dashboard.json"):
        data=read_regular(safe_path(bundle,name))
        require(sha(data)=="sha256:"+manifest["files"][name],"unsigned observability asset")
        result[name]=data.decode()
    return result


def render(root, source, images, *, network=NETWORK, measured=False, sealed_assets=None):
    require(re.fullmatch(r"[a-f0-9]{40}",source) and network==NETWORK,
            "exact named LAB identity required")
    require(root.is_dir() and not root.is_symlink() and not (root/"e17-observability").exists(),
            "fresh companion directory")
    for role,repository in (("prometheus","prom/prometheus"),("grafana","grafana/grafana")):
        row=images[role]
        pattern=(r"(?:docker[.]io/)?"+repository if sealed_assets is None else
                 r"127[.]0[.]0[.]1:15080/aiops-v3/"+role)
        require(re.fullmatch(pattern+r"@sha256:[a-f0-9]{64}",row["reference"])
                and re.fullmatch(r"sha256:[a-f0-9]{64}",row["engine_image_id"]),
                "immutable companion image required")
    def asset(name):
        return (KIT/name).read_text() if sealed_assets is None else sealed_assets[name]
    original=yaml.safe_load(asset("multiconsole/alert-prometheus.yml"))
    # Reuse the same native five-scrape configuration; alerting is outside
    # this two-service companion and must not reference an absent service.
    config={k:original[k] for k in ("global","scrape_configs")}
    actual={}
    for job in config["scrape_configs"]:
        name=job["job_name"]
        require(name not in actual and job["metrics_path"]=="/metrics"
                and set(job)=={"job_name","metrics_path","scrape_timeout","static_configs"}
                and len(job["static_configs"])==1
                and set(job["static_configs"][0])=={"targets"}
                and len(job["static_configs"][0]["targets"])==1,"scrape contract")
        actual[name]=job["static_configs"][0]["targets"][0]
    require(actual==JOBS,"unexpected scrape target")
    dest=root/"e17-observability"
    assets={"prometheus.yml":yaml.safe_dump(config,sort_keys=False),
            **{name:asset("observability/"+name) for name in
               ("grafana-datasource.yml","grafana-provider.yml","grafana-dashboard.json")}}
    ds=yaml.safe_load(assets["grafana-datasource.yml"])["datasources"]
    require(len(ds)==1 and ds[0]["uid"]=="v3-lab-prometheus"
            and ds[0]["url"]=="http://prometheus:9090" and ds[0]["editable"] is False,
            "unexpected Grafana datasource")
    require(json.loads(assets["grafana-dashboard.json"])["uid"]=="aiops-v3-lab","dashboard UID")
    dest.mkdir(mode=0o755)
    if measured:
        from named_e17_measured_assets import configure, initialize
        configured,provider=configure(config,yaml.safe_load(assets["grafana-provider.yml"]))
        assets["prometheus.yml"]=yaml.safe_dump(configured,sort_keys=False)
        assets["grafana-provider.yml"]=yaml.safe_dump(provider,sort_keys=False)
        initialize(dest)
    for name,value in assets.items():
        path=dest/name
        with path.open("x") as f: f.write(value)
        path.chmod(0o644)
    def mount(name,target):
        return {"type":"bind","source":str(dest.resolve()/name),"target":target,
                "read_only":True,"bind":{"create_host_path":False}}
    common={"pull_policy":"never","platform":"linux/amd64","cap_drop":["ALL"],
            "security_opt":["no-new-privileges:true"]}
    compose={"services":{
        "prometheus":{**common,"image":images["prometheus"]["reference"],
            "command":["--config.file=/etc/prometheus/prometheus.yml","--storage.tsdb.path=/prometheus",
                       "--storage.tsdb.retention.time=1d"],
            "networks":["backend","observability"],
            "volumes":[mount("prometheus.yml","/etc/prometheus/prometheus.yml"),
                       {"type":"volume","source":"prometheus-data","target":"/prometheus"}]},
        "grafana":{**common,"image":images["grafana"]["reference"],
            "environment":{"GF_SECURITY_ADMIN_USER":"admin",
                "GF_SECURITY_ADMIN_PASSWORD":"${V3_GRAFANA_PASSWORD:?private LAB password required}",
                "GF_AUTH_ANONYMOUS_ENABLED":"false","GF_USERS_ALLOW_SIGN_UP":"false",
                "GF_ANALYTICS_REPORTING_ENABLED":"false","GF_ANALYTICS_CHECK_FOR_UPDATES":"false",
                "GF_ANALYTICS_CHECK_FOR_PLUGIN_UPDATES":"false"},
            "networks":["observability"],
            "volumes":[mount("grafana-datasource.yml","/etc/grafana/provisioning/datasources/v3.yml"),
                       mount("grafana-provider.yml","/etc/grafana/provisioning/dashboards/v3.yml"),
                       mount("grafana-dashboard.json","/var/lib/grafana/dashboards/v3.json"),
                       {"type":"volume","source":"grafana-data","target":"/var/lib/grafana"}]}},
        "networks":{"backend":{"external":True,"name":network},"observability":{"internal":True}},
        "volumes":{"prometheus-data":{},"grafana-data":{}}}
    if measured:
        from named_e17_measured_assets import DASH_PATH, SD_PATH
        compose["services"]["prometheus"]["volumes"].append(
            mount("measured-discovery",str(Path(SD_PATH).parent)))
        compose["services"]["grafana"]["volumes"].append(
            mount("measured-dashboards",DASH_PATH))
    path=dest/"compose.json"
    with path.open("x") as f: json.dump(compose,f,sort_keys=True,indent=2)
    receipt={"classification":"V3_E17_OBSERVABILITY_COMPANION_RENDERED","source_sha":source,
             "network":network,"scrape_targets":actual,"published_host_ports":0,
             "compose_sha256":digest(compose),"runtime_qualified":False,"production_authorized":False}
    return path,receipt


def companion_exit_summary(docker, compose, role, project, image, *, known_id=None):
    """Bounded diagnostic only; never grant or substitute a container identity."""
    result={"classification":"V3_E17_OBSERVABILITY_COMPANION_EXIT",
            "role":role,"status":"UNAVAILABLE","container_id":None,
            "exit_code":None,"oom_killed":None,"production_authorized":False}
    try:
        require(role in ("prometheus","grafana"),"unexpected companion role")
        cid=known_id if known_id is not None else compose("ps","-a","-q",role).decode().strip()
        require(isinstance(cid,str) and re.fullmatch(r"[a-f0-9]{64}",cid),"missing diagnostic container")
        row,=json.loads(docker("inspect","--type","container",cid))
        require(row["Id"]==cid and row["Image"]==image
                and row["Config"]["Labels"]["com.docker.compose.project"]==project
                and row["Config"]["Labels"]["com.docker.compose.service"]==role,
                "foreign diagnostic container")
        state=row["State"]
        require(state["Status"] in ("created","running","paused","restarting","removing","exited","dead")
                and type(state["ExitCode"]) is int and 0<=state["ExitCode"]<=255
                and type(state["OOMKilled"]) is bool,"invalid diagnostic state")
        result.update(status=state["Status"].upper(),container_id=cid,
                      exit_code=state["ExitCode"],oom_killed=state["OOMKilled"])
    except Exception:
        # Docker/JSON/identity failure must not mask the original qualification error.
        pass
    return result


@contextmanager
def observe_episode(docker, root, source, sql, emit, *, measured=False,
                    signed_images=None, support_sha=None):
    """Keep the same native collector alive from baseline to terminal readback."""
    import os
    import secrets
    from importlib import import_module

    project="v3-e17-observability-ci"
    if signed_images is None:
        source_ok=(os.getenv("GITHUB_REF_NAME")=="archive/v3-e17-glpi-native-live-20261209"
                   and os.getenv("GITHUB_SHA")==source and support_sha is None)
    else:
        from named_e17_signed_companion import source_allowed
        source_ok=source_allowed(source, True)
    require(os.getenv("GITHUB_ACTIONS")=="true" and os.getenv("RUNNER_ENVIRONMENT")=="github-hosted"
            and source_ok and os.getuid()!=0
            and os.getenv("DOCKER_HOST")==f"unix:///run/user/{os.getuid()}/docker.sock"
            and root==Path("/tmp/aiops-v3-rootless-ci")
            and root.stat().st_uid==os.getuid() and not root.stat().st_mode&0o077
            and b"name=rootless" in docker("info","--format","{{json .SecurityOptions}}")
            and docker("info","--format","{{.DockerRootDir}}").decode().strip()==str(root/"docker-data"),
            "disposable source-bound E17 LAB required")
    require(docker("network","inspect",NETWORK,"--format","{{.Internal}}").strip()==b"true",
            "private incident network")
    for kind in ("container","volume","network"):
        require(not docker(kind,"ls","-aq" if kind=="container" else "-q",
                           "--filter","label=com.docker.compose.project="+project).strip(),"existing companion")
    browser_name="v3-retained-observability-browser"
    require(not docker("ps","-aq","--filter","name=^/"+browser_name+"$").strip(),"existing capture browser")
    if signed_images is None:
        images={}
        # Resolve the previously used LAB image versions, then run only their immutable digest.
        for role,repository,tag in (("prometheus","prom/prometheus","v3.14.0"),("grafana","grafana/grafana","13.2.2")):
            tagged=repository+":"+tag
            docker("pull","--platform","linux/amd64",tagged,timeout=420)
            row,=json.loads(docker("image","inspect",tagged))
            refs=[v for v in row["RepoDigests"] if re.fullmatch(r"(?:docker[.]io/)?"+repository+r"@sha256:[a-f0-9]{64}",v)]
            require(len(refs)==1 and row["Os"]=="linux" and row["Architecture"]=="amd64","companion image identity")
            pinned,=json.loads(docker("image","inspect",refs[0]))
            require(pinned["Id"]==row["Id"],"resolved image changed")
            images[role]={"reference":refs[0],"engine_image_id":row["Id"]}
        demo=json.loads((root/"named-demo-images.json").read_text())
        require(demo["source_sha"]==source and demo["production_authorized"] is False,"foreign browser manifest")
        browser=demo["browser_id"]
        require(re.fullmatch(r"sha256:[a-f0-9]{64}",browser),"browser engine identity")
        images["enterprise-browser"]={"reference":browser,"engine_image_id":browser}
        sealed_assets=None
    else:
        require(set(signed_images)=={"prometheus","grafana","enterprise-browser"},"exact observability roles")
        require(re.fullmatch(r"sha256:[a-f0-9]{64}",support_sha or ""),"signed support digest required")
        images={}
        for role,expected in signed_images.items():
            ref=expected["reference"]
            require(re.fullmatch(r"127[.]0[.]0[.]1:15080/aiops-v3/"+role+r"@sha256:[a-f0-9]{64}",ref),
                    "foreign companion reference")
            row,=json.loads(docker("image","inspect",ref))
            require(ref in row["RepoDigests"] and row["Id"]==expected["engine_image_id"]
                    and row["Os"]=="linux" and row["Architecture"]=="amd64","foreign restored companion")
            images[role]=dict(expected)
            if role=="enterprise-browser":
                require(row["Config"]["Labels"]["org.opencontainers.image.revision"]==source,"foreign browser source")
        browser=images["enterprise-browser"]["engine_image_id"]
        images["enterprise-browser"]["reference"]=browser
        sealed_assets=signed_assets(root/"receiver-inbox/bundle",support_sha)
    path,receipt=render(root,source,images,measured=measured,sealed_assets=sealed_assets)
    if signed_images is not None:
        receipt.update(signed_images=signed_images,support_manifest_sha256=support_sha)
    emit("named-observability-render.json",receipt)
    env={k:v for k,v in os.environ.items() if not k.startswith(("COMPOSE_","V3_"))}
    env["V3_GRAFANA_PASSWORD"]=secrets.token_hex(32)
    print("::add-mask::"+env["V3_GRAFANA_PASSWORD"],flush=True)
    # Compose receives the password through a private env file, never argv.
    envfile=path.parent/"private.env"
    fd=os.open(envfile,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,"w") as f: f.write("V3_GRAFANA_PASSWORD="+env["V3_GRAFANA_PASSWORD"]+"\n")
    args=("compose","--project-name",project,"--env-file",str(envfile),"-f",str(path))
    def run(*a,**kw): return docker(*args,*a,**kw)
    known_companions={}
    def emit_exit(role, cid=None):
        try:
            diagnostic=companion_exit_summary(docker,run,role,project,images[role]["engine_image_id"],
                                              known_id=known_companions.get(role,cid))
            emit("named-observability-companion-exit.json",{**diagnostic,"source_sha":source})
            print("Companion exit diagnostic: "+json.dumps(diagnostic,sort_keys=True),flush=True)
        except Exception:
            pass
    def identity(role):
        cid=run("ps","-a","-q",role).decode().strip()
        if not re.fullmatch(r"[a-f0-9]{64}",cid):
            emit_exit(role)
        require(re.fullmatch(r"[a-f0-9]{64}",cid),f"missing or duplicate companion: {role}")
        row,=json.loads(docker("inspect","--type","container",cid))
        state=row["State"]
        if state["Running"] is not True:
            emit_exit(role,cid)
            raise ValueError(f"stopped companion: {role}")
        nets={project+"_observability"}|({NETWORK} if role=="prometheus" else set())
        require(row["State"]["Running"] is True and row["Image"]==images[role]["engine_image_id"]
                and row["Config"]["Image"]==images[role]["reference"]
                and row["Config"]["Labels"]["com.docker.compose.project"]==project
                and set(row["NetworkSettings"]["Networks"])==nets and not row["HostConfig"]["PortBindings"]
                and not row["HostConfig"]["Privileged"],"foreign companion")
        known_companions.setdefault(role,cid)
        return cid
    def counts():
        q="""BEGIN TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY;
SELECT json_build_object('aiops_runs_total',(select count(*) from aiops.runs),
'aiops_twin_nodes',(select count(*) from aiops.twin_nodes),
'aiops_evidence_total',(select count(*) from aiops.evidence));
COMMIT;"""
        return json.loads(sql(q))
    expected=counts()
    try:
        run("up","-d","--no-build","--pull","never",timeout=180)
        prom,graf=identity("prometheus"),identity("grafana")
        require(docker("network","inspect",project+"_observability","--format","{{.Internal}}").strip()==b"true","nonprivate companion")
        # Use the same immutable browser appliance for a read-only native API probe.
        probe="""import json,sys,time
from urllib.request import urlopen
from urllib.parse import urlencode
expected=json.loads(sys.argv[1])
jobs=json.loads(sys.argv[2])
metric_jobs={'aiops_runs_total':'v3-core','aiops_twin_nodes':'v3-twin','aiops_evidence_total':'v3-evidence'}
def get(path):
    with urlopen('http://127.0.0.1:9090'+path,timeout=5) as r:
        return json.loads(r.read(4194305))
for i in range(60):
    try:
        rows=get('/api/v1/targets')['data']['activeTargets']
        assert len(rows)==len(jobs) and {r['labels']['job'] for r in rows}==set(jobs)
        assert all(r['health']=='up' for r in rows)
        actual={}
        for name,value in expected.items():
            r=get('/api/v1/query?'+urlencode({'query':name+'{job="'+metric_jobs[name]+'"}'}))
            series=r['data']['result']
            assert r['status']=='success' and len(series)==1 and float(series[0]['value'][1])==value
            actual[name]=value
        print(json.dumps({'targets':sorted(jobs),'metrics':actual}))
        break
    except Exception:
        if i==59: raise RuntimeError('native scrape readback failed') from None
        time.sleep(2)
"""
        def read_native(expected):
            got=json.loads(docker("run","--rm","--network","container:"+prom,"--pull","never",
                "--user","1000:1000","--read-only","--cap-drop","ALL","--security-opt","no-new-privileges",
                "--entrypoint","python",browser,"-B","-c",probe,json.dumps(expected),json.dumps(JOBS),timeout=200))
            require(got=={"targets":sorted(JOBS),"metrics":expected},"native metric mismatch")
            return got
        baseline=expected
        baseline_read=read_native(baseline)
        baseline_at=int(time.time())
        emit("named-observability-baseline.json",{"classification":"V3_E17_OBSERVABILITY_BASELINE",
             "source_sha":source,"metrics":baseline,"targets":baseline_read["targets"],
             "observed_at":baseline_at,"production_authorized":False})
        def finish(episode):
            rid=episode["run_id"]
            require(re.fullmatch(r"RUN-[A-F0-9]{16}",rid),"exact incident identity")
            require(identity("prometheus")==prom and identity("grafana")==graf,
                    "companion changed since baseline")
            expected=counts()
            got=read_native(expected)
            emit("named-prometheus-native.json",{"classification":"V3_E17_NATIVE_PROMETHEUS_READBACK",
                 "result":"PASS","source_sha":source,"run_id":rid,"incident_id":episode["incident_id"],
                 "images":images,"metrics":expected,"targets":got["targets"],"aggregate_only":True,
                 "production_authorized":False})
            # The retained journey checks Grafana's native proxy and visible values.
            capture=import_module("full-enterprise-retained-observability").capture
            dashboard = (json.loads(sealed_assets["observability/grafana-dashboard.json"])
                         if sealed_assets is not None else None)
            proof=capture(graf,images,env,root,rid,expected,source_sha=source,
                          history_start=baseline_at,dashboard=dashboard)
            require(proof["metrics"]==expected and counts()==expected
                    and identity("prometheus")==prom and identity("grafana")==graf,
                    "live metric or companion changed")
            emit("named-observability-result.json",{"classification":"V3_E17_OBSERVABILITY_COMPANION",
                 "result":"PASS","source_sha":source,"run_id":rid,"incident_id":episode["incident_id"],
                 "metrics":expected,"grafana_capture_sha256":proof["sha256"],"aggregate_only":True,
                 "incident_latency_qualified":False,"production_authorized":False,
                 "baseline_at":baseline_at,"baseline_metrics":baseline,"history_required":True})
            if measured:
                def finish_measured(core,report):
                    from named_e17_measured_runtime import run_once
                    dirs={role:path.parent/name for role,name in (("discovery","measured-discovery"),
                            ("dashboards","measured-dashboards"),("exporter","measured-exporter"))}
                    run_once(docker,root,source,core,report,dirs,images,prom,graf,
                             project+"_observability",envfile,emit)
                    require(counts()==expected and identity("prometheus")==prom
                            and identity("grafana")==graf,"measured companion changed canonical counts")
                return finish_measured
        yield finish
    finally:
        try:
            if docker("ps","-aq","--filter","name=^/"+browser_name+"$").strip():
                docker("rm","-f",browser_name,timeout=30)
        finally:
            run("down","--volumes",timeout=120)
            envfile.unlink(missing_ok=True)
