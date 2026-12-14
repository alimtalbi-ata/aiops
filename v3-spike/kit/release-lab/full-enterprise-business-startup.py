"""Start six installed business services on the already admitted LAB daemon.

No new import, build, source mount, workflow execution or customer credentials.
Requires live technical project with its original private env. Mattermost callback
is intentionally not started before the real private relay is provisioned.
Caller owns the technical project and may perform further checks inside context.
"""
from contextlib import contextmanager
import hashlib
import importlib
import json
import os
from pathlib import Path
import re
import secrets
import socket
import subprocess
import time
from urllib.request import build_opener, ProxyHandler, HTTPRedirectHandler

from oci_transport import read_bom, require, digest, ENTERPRISE_CONSOLE_SERVICES, BUSINESS_SERVICES
cold=importlib.import_module("full-enterprise-cold-oci")
BASE_ROLES=ENTERPRISE_CONSOLE_SERVICES-{"e17-target","capacity-client","enterprise-owner","enterprise-browser"}
PROFILES={
    "n8n": {"n8n":"n8n","n8n-intake":"n8n-intake"},
    "glpi": {"db":"glpi-db","glpi":"glpi"},
    "mattermost": {"db":"mattermost-db","mattermost":"mattermost","callback":"mattermost-callback"},
}
TECHNICAL_SECRET_BYTES={"V3_DB_PASSWORD":24,"V3_LAB_TOKEN":32,"V3_GRAFANA_PASSWORD":32}
SECRETS=tuple(TECHNICAL_SECRET_BYTES)

def technical_credentials():
    return {k:secrets.token_hex(n) for k,n in TECHNICAL_SECRET_BYTES.items()}

def validate_technical_credentials(env):
    require(all(isinstance(env.get(k),str) and re.fullmatch(r"[a-f0-9]{"+str(2*n)+"}",env[k])
                for k,n in TECHNICAL_SECRET_BYTES.items()),"existing private technical credentials")

def execute(*args,env=None,timeout=300):
    try:
        return subprocess.check_output(["docker",*args],env=env,stderr=subprocess.PIPE,timeout=timeout)
    except (subprocess.CalledProcessError,subprocess.TimeoutExpired):
        raise RuntimeError("LAB Docker operation failed: "+args[0]) from None

def validate_config(profile, cfg, images, bundle, binding):
    roles=PROFILES[profile]
    if profile=="n8n":
        roles={**{k:k for k in BASE_ROLES},**roles}
    require(set(cfg["services"])==set(roles),"unexpected Compose service closure")
    for service,role in roles.items():
        row=cfg["services"][service]
        require(row["image"]==images[role]["reference"] and "build" not in row
                and not row.get("privileged") and not row.get("devices")
                and not row.get("network_mode"),"foreign service or unsafe configuration")
        for p in row.get("ports",[]):
            require(p.get("host_ip")=="127.0.0.1" and str(p.get("published")) not in ("7770","7777","7790"),"nonprivate port")
        for v in row.get("volumes",[]):
            require(v["target"]!="/var/run/docker.sock","socket mount")
            if v["type"]=="bind":
                path=Path(v["source"]).resolve()
                allowed=(path.is_relative_to(bundle.resolve()) and role in BASE_ROLES) or (role=="mattermost-callback" and path==binding)
                require(allowed and v.get("read_only") is True,"foreign bind input")
        if role in BUSINESS_SERVICES:
            require(row.get("pull_policy")=="never" and row.get("platform")=="linux/amd64","business image policy")
    require(cfg["networks"]["backend"]["internal"] is True,"backend not isolated")
    if profile=="n8n":
        require(cfg["networks"]["n8n_integration"]["internal"] is True,"n8n network")
        for role,nets in (("n8n",{"n8n_integration"}),("n8n-intake",{"backend","n8n_integration"})):
            row=cfg["services"][role]
            require(set(row["networks"])==nets and not row.get("ports"),"n8n isolation")
        require(not {"V3_LAB_TOKEN","V3_N8N_INTAKE_TOKEN"} & set(cfg["services"]["n8n"].get("environment",{})),"n8n credential boundary")

def available_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0))
        port=sock.getsockname()[1]
    require(port not in (7770,7777,7790),"reserved port")
    return str(port)

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None

def wait_http(port,path,check):
    from urllib.error import HTTPError
    opener=build_opener(ProxyHandler({}),NoRedirect())
    for i in range(90):
        try:
            with opener.open("http://127.0.0.1:"+port+path,timeout=5) as response:
                raw=response.read(1024*1024+1)
                require(len(raw)<=1024*1024,"oversize health response")
                if check(response.status,raw): return
        except HTTPError as exc:
            if check(exc.code,b""): return
        except OSError:
            pass
        if i==89: raise RuntimeError("business HTTP readiness failed")
        time.sleep(2)

@contextmanager
def business_services(args, technical_project, technical_env, *, intake_probe=False, converged=False,
                      evidence_precheck=False, measurement_probe=False):
    require(type(measurement_probe) is bool and (not measurement_probe or evidence_precheck),
            "measurement requires authenticated Core precheck")
    require(type(evidence_precheck) is bool and (not evidence_precheck or (
        converged and intake_probe and not getattr(args,"converged_glpi",False)
        and os.getenv("V3_FULL_INSTALLED_GLPI_TICKET","0")=="0")),
        "explicit Evidence precheck profile required")
    require(type(converged) is bool,"explicit startup profile")
    from full_enterprise_producer_pins import CONVERGED_SOURCE, CONVERGED_RUN, CONVERGED_RECEIVER
    source,producer_run,branch=(CONVERGED_SOURCE,CONVERGED_RUN,CONVERGED_RECEIVER) if converged else (cold.SOURCE,cold.PRODUCER_RUN,cold.BRANCH)
    from full_enterprise_intake_profile import receiver_branch
    branch=receiver_branch(args,branch)
    require(not converged or intake_probe==getattr(args,"converged_intake_only",False),"intake profile mismatch")
    root=cold.ROOT
    require(os.getenv("GITHUB_ACTIONS")=="true" and os.getenv("RUNNER_ENVIRONMENT")=="github-hosted"
            and os.getenv("GITHUB_REF_NAME")==branch and os.getuid()!=0
            and os.getenv("DOCKER_HOST")==f"unix:///run/user/{os.getuid()}/docker.sock","isolated CI only")
    require(root.resolve()==root and root.stat().st_uid==os.getuid() and root.stat().st_mode & 0o777==0o700,"private receiver root")
    require(re.fullmatch(r"v3-[a-z0-9-]{1,60}",technical_project),"private project")
    validate_technical_credentials(technical_env)
    _,_,bom,_=cold.admit(root,args,source=source,named_e17=converged)
    bundle=root/"receiver-inbox/bundle"
    out=root/"full-receiver-proof"
    receipt=json.loads((out/"receipt.json").read_bytes())
    images=json.loads((out/"cold-images.json").read_bytes())
    daemon=execute("info","--format","{{.ID}}").decode().strip()
    require("name=rootless" in execute("info","--format","{{json .SecurityOptions}}").decode()
            and execute("info","--format","{{.DockerRootDir}}").decode().strip()==str(root/"docker-data"),"wrong daemon")
    require(receipt["classification"]=="V3_FULL_ENTERPRISE_COLD_OCI_READBACK_ONLY"
            and receipt["result"]=="PASS" and receipt["source_sha"]==source
            and receipt["producer_run"]==producer_run and receipt["bom_sha256"]==args.bom_sha
            and receipt["archive_sha256"]==args.archive_sha and receipt["receiver_daemon"]==daemon
            and receipt["producer_daemon"]==args.producer_daemon and receipt["images"]==24
            and set(images)==set(bom["images"]),"cold receipt mismatch")
    for role,row in images.items():
        require(row["reference"]==bom["images"][role]["reference"]
                and row["config_digest"]==bom["images"][role]["config_digest"],"foreign cold image")
        info,=json.loads(execute("image","inspect",row["reference"]))
        require(info["Id"]==row["engine_image_id"] and row["reference"] in info["RepoDigests"],"local identity changed")
    # Compose names are unique in this runner. Callback gets an empty, private
    # binding directory solely for interpolation; never start it in this phase.
    binding=root/"full-business-empty-binding";binding.mkdir(mode=0o700)
    env={k:v for k,v in os.environ.items() if not k.startswith(("COMPOSE_","V3_","MM_","GLPI_"))}
    env.update({k:technical_env[k] for k in SECRETS})
    for k in ("V3_N8N_ENCRYPTION_KEY","V3_N8N_INTAKE_TOKEN","GLPI_LAB_DB_PASSWORD",
              "GLPI_LAB_ROOT_PASSWORD","MM_DB_PASSWORD"):
        env[k]=secrets.token_hex(32 if k=="V3_N8N_INTAKE_TOKEN" else 24);print("::add-mask::"+env[k],flush=True)
    env.update(GLPI_LAB_PORT=available_port(),MM_LAB_PORT=available_port(),MM_LAB_BINDING_DIR=str(binding))
    require(env["GLPI_LAB_PORT"]!=env["MM_LAB_PORT"] and env["V3_N8N_INTAKE_TOKEN"]!=env["V3_LAB_TOKEN"],"port or credential collision")
    projects={"n8n":technical_project,"glpi":"v3-full-glpi-ci","mattermost":"v3-full-mm-ci"}
    commands={}
    configs={}
    for profile,project in projects.items():
        names=["compose."+profile+".yml"]
        if profile=="n8n": names=["compose.yml","compose.consoles.yml",*names]
        cmd=["compose","--project-name",project,"--project-directory",str(bundle)]
        for name in names: cmd+=["-f",str(bundle/name)]
        if profile=="n8n": cmd+=["--profile","n8n-lab"]
        commands[profile]=cmd
        configs[profile]=json.loads(execute(*cmd,"config","--format","json",env=env))
        validate_config(profile,configs[profile],images,bundle,binding)
    def inspect(profile,service,role):
        cid=execute(*commands[profile],"ps","-q",service,env=env).decode().strip()
        require(re.fullmatch(r"[a-f0-9]{12,64}",cid),"container missing")
        row,=json.loads(execute("inspect",cid))
        require(row["State"]["Running"] and row["Image"]==images[role]["engine_image_id"]
                and row["Config"]["Image"]==images[role]["reference"] and not row["HostConfig"]["Privileged"],"container identity")
        require(set(row["NetworkSettings"]["Networks"])=={projects[profile]+"_"+n for n in configs[profile]["services"][service]["networks"]},"container networks")
        return {"container_id":row["Id"],"image_id":row["Image"]}
    baseline={k:inspect("n8n",k,k) for k in BASE_ROLES}
    for p in ("glpi","mattermost"):
        require(not execute(*commands[p],"ps","-aq",env=env).strip(),"project not empty")
    started=[]
    try:
        for profile,services in (("n8n",("n8n-intake","n8n")),("glpi",("db","glpi")),("mattermost",("db","mattermost"))):
            started.append((profile,services))
            execute(*commands[profile],"up","-d","--no-build","--pull","never","--wait","--wait-timeout","300",*services,env=env,timeout=420)
        # Reuse actual n8n Node runtime for namespace and local HTTP checks.
        probe="""const d=require('node:dns').promises;(async()=>{if(process.env.V3_LAB_TOKEN||process.env.V3_N8N_INTAKE_TOKEN)throw Error('credential');await d.lookup('n8n-intake');try{await d.lookup('core');throw Error('backend reachable')}catch(e){if(!['ENOTFOUND','EAI_AGAIN'].includes(e.code))throw e;}for(const u of ['http://n8n-intake:8188/health','http://127.0.0.1:5678/healthz']){if(!(await fetch(u)).ok)throw Error('health')}})().catch(()=>process.exit(1))"""
        for i in range(60):
            try:
                execute(*commands["n8n"],"exec","-T","n8n","node","-e",probe,env=env,timeout=15);break
            except RuntimeError:
                if i==59: raise
                time.sleep(2)
        wait_http(env["GLPI_LAB_PORT"],"/",lambda status,raw:status in (200,301,302,303))
        wait_http(env["MM_LAB_PORT"],"/api/v4/system/ping",lambda status,raw:status==200 and json.loads(raw).get("status")=="OK")
        result={PROFILES[p][s]:inspect(p,s,PROFILES[p][s]) for p,ss in started for s in ss}
        require({k:inspect("n8n",k,k) for k in BASE_ROLES}==baseline,"technical project changed")
        require(not execute(*commands["mattermost"],"ps","-aq","callback",env=env).strip(),"unbound callback started")
        cold.write(out/"business-startup.json",{"classification":"V3_FULL_ENTERPRISE_BUSINESS_STARTUP_ONLY","result":"PASS",
            "source_sha":source,"receiver_daemon":daemon,"bom_sha256":args.bom_sha,
            "services":result,"technical_services_unchanged":len(baseline),"mattermost_callback":"NOT_STARTED_UNBOUND",
            "glpi_http_only":True,"mattermost_ping_only":True,"n8n_health_and_isolation_only":True,
            "workflow_executed":False,"business_campaign_executed":False,"runtime_qualified":False,"production_authorized":False})
        if intake_probe:
            n8n_probe=importlib.import_module("full-enterprise-n8n-intake")
            intake=n8n_probe.run_once(commands["n8n"],env,bundle,result["n8n-intake"]["container_id"],
                                     source,daemon,args.bom_sha,args.archive_sha,
                                     out/"n8n-installed-failure.json")
            for i in range(60):
                try:
                    execute(*commands["n8n"],"exec","-T","n8n","node","-e",probe,env=env,timeout=15)
                    break
                except RuntimeError:
                    if i==59: raise
                    time.sleep(2)
            require(inspect("n8n","n8n","n8n")==result["n8n"],"n8n server identity changed")
            cold.write(out/"n8n-installed-intake.json",intake)
            if evidence_precheck:
                from installed_n8n_core_readback import check_on_receiver, check_measurement_on_receiver
                def core_identity():
                    return inspect("n8n","core","core")["container_id"]
                pins={
                    "source_sha":source,"receiver_daemon":daemon,
                    "bom_sha256":args.bom_sha,"archive_sha256":args.archive_sha,
                }
                read_args=(intake,pins,baseline["core"]["container_id"],core_identity,execute,env)
                if measurement_probe:
                    from installed_n8n_measurement_receiver import measure_on_receiver
                    measured=check_measurement_on_receiver(*read_args, measure=lambda run: measure_on_receiver(
                        run,technical_project,baseline["core"],root,execute,env))
                    proof=measured["core_readback"]
                    cold.write(out/"n8n-installed-measurement.json",measured)
                else:
                    proof=check_on_receiver(*read_args)
                    proof.pop("core_admission_sha256")  # preserve the installed readback-only report schema
                cold.write(out/"n8n-installed-core-readback.json",proof)
            glpi_mode=os.getenv("V3_FULL_INSTALLED_GLPI_TICKET","0")
            require(glpi_mode in ("0","1"),"explicit GLPI mode")
            if glpi_mode=="1":
                glpi_probe=importlib.import_module("full-enterprise-glpi-intake")
                ticket=glpi_probe.run_once(commands["glpi"],env,out/"n8n-installed-intake.json",
                                           result["glpi"],daemon,args.bom_sha,args.archive_sha)
                cold.write(out/"glpi-installed-ticket.json",ticket)
        else:
            require(os.getenv("V3_FULL_INSTALLED_GLPI_TICKET","0")=="0","GLPI needs canonical intake")
        if getattr(args,"converged_glpi",False):
            # Private handles stay in this receiver process and are never serialized.
            class RunningServices(dict):
                pass
            result=RunningServices(result)
            result.glpi_command=commands["glpi"]
            result.glpi_env=env
        yield result
    finally:
        for p,ss in reversed(started):
            execute(*commands[p],"stop",*ss,env=env,timeout=120)
