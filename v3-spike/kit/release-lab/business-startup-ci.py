"""Hosted rootless startup and native synthetic n8n admission gate."""
from importlib import import_module
import json
import os
from pathlib import Path
import secrets
import socket
import runpy
import subprocess
import time
import qualify_installed_n8n as n8n_qualification
from installed_sql_witness import witness as installed_sql_witness
import qualify_installed_glpi as glpi_qualification
from urllib.error import URLError

cold = import_module("console-cold-receiver")
assembly = import_module("stage-business-companions")
BRANCH = "v3-spike/po-business-oci-stage-20261204"

def require(ok, message):
    if not ok:
        raise RuntimeError(message)

def project_cmd(project, paths, profiles=()):
    cmd = ["docker", "compose", "--project-name", project]
    for name in paths:
        cmd.extend(("-f", str(name)))
    for profile in profiles:
        cmd.extend(("--profile", profile))
    return cmd

def run(cmd, env, *args, timeout=360, stdin=None):
    result = subprocess.run([*cmd, *args], env=env, input=stdin, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, timeout=timeout, check=False)
    require(result.returncode == 0, "compose failed at " + args[0])
    return result.stdout.decode().strip()

def port_pair():
    with socket.socket() as a, socket.socket() as b:
        for sock in (a, b):
            sock.bind(("127.0.0.1", 0))
        values = [s.getsockname()[1] for s in (a, b)]
    require(not set(values).intersection({7770, 7777, 7790, 15080}), "reserved port")
    return [str(v) for v in values]

def wait(check, label):
    for attempt in range(60):
        try:
            if check():
                return
        except (URLError, OSError, RuntimeError, ValueError):
            pass
        if attempt != 59:
            time.sleep(2)
    raise RuntimeError(label + " did not become ready")

def installed_incident(cmd, env, root, daemon, *, sql_capture=False):
    # Reuse the installed GAMMA canonical ingestion route and the two
    # explicitly synthetic signals from the qualified source handoff pattern.
    # Sole caller is the validated private n8n callback.
    program = r'''
import json, re
from urllib.request import build_opener, ProxyHandler, Request
origin = "http://127.0.0.1:18080"
opener = build_opener(ProxyHandler({}))
def request(path, data=None):
    raw = None if data is None else json.dumps(data).encode()
    headers = {} if raw is None else {"Content-Type":"application/json","Origin":origin}
    with opener.open(Request(origin + path, data=raw, headers=headers), timeout=35) as response:
        payload = response.read(1048577)
        if response.status != 200 or len(payload) > 1048576:
            raise RuntimeError("unverified local response")
        return json.loads(payload)
rows = [dict(id="installed-demo-" + phase, kind="metric", source="synthetic-bound-n8n",
             resource="NODE-CI-ROOT", severity="critical", tenant="synthetic-demo",
             synthetic=True, observation={"metric":"latency_ms","phase":phase,"value":value})
        for phase,value in (("baseline",40),("incident",160))]
created = request("/api/v1/ingest/create", rows)
run = created["core"]["run"]
rid,iid = run["run_id"],run["incident_id"]
if (not re.fullmatch(r"RUN-[A-F0-9]{16}",rid) or not re.fullmatch(r"INC-CI-INGEST-[a-f0-9]{32}",iid)
        or run["mode"] != "DEMO" or created["production_authorized"] is not False):
    raise RuntimeError("unverified canonical admission")
readback = request("/api/v1/incident-context/dynamic?run_id="+rid)
def index(items):
    return {row["evidence_id"]:row["payload_hash"] for row in items}
observed = index(readback["context"]["evidence"])
if (readback["core"]["run"]["run_id"]!=rid or readback["core"]["run"]["incident_id"]!=iid
        or readback["production_authorized"] is not False
        or len(observed)!=2 or observed!=index(created["stored_evidence"])):
    raise RuntimeError("canonical evidence mismatch")
print(json.dumps({"run_id":rid,"incident_id":iid,"evidence":observed}))
'''
    if sql_capture:
        program = program.replace("synthetic-bound-n8n", "synthetic-installed-postgres-witness")
    def sql(query):
        return run(cmd, env, "exec", "-T", "postgres", "psql", "-v", "ON_ERROR_STOP=1",
                   "-U", "aiops", "-d", "aiops", "-Atc", query)
    before = sql("select count(*) from aiops.execution_receipts")
    output = subprocess.run([*cmd, "exec", "-T", "gamma", "python3", "-"],
                            input=program, text=True, env=env, capture_output=True, timeout=100)
    require(output.returncode == 0, "installed GAMMA synthetic admission or readback failed")
    result = json.loads(output.stdout)
    rid,iid = result["run_id"],result["incident_id"]
    import re
    require(re.fullmatch(r"RUN-[A-F0-9]{16}",rid) and re.fullmatch(r"INC-CI-INGEST-[a-f0-9]{32}",iid),
            "unverified SQL identity")
    pg_witness = installed_sql_witness(run, cmd, env, result)
    require(sql("select count(*) from aiops.execution_receipts") == before,
            "global SQL execution count changed")
    pg_witness.update(receiver_sha=os.environ["GITHUB_SHA"], receiver_daemon=daemon)
    cold.write(root / "receiver-proof/installed-postgres-witness.json", pg_witness)
    result.update(classification="V3_INSTALLED_GAMMA_SYNTHETIC_READBACK",result="PASS",
                  receiver_sha=os.environ["GITHUB_SHA"],receiver_daemon=daemon,postgres_verified=True,
                  glpi_readback=False,mattermost_readback=False,
                  temporal_readback=False,execution_submitted=False,production_authorized=False)
    cold.write(root / "receiver-proof/installed-incident.json", result)
    print(json.dumps(result,sort_keys=True),flush=True)
    return result

def on_started(bundle, base_env, daemon):
    root = cold.ROOT
    stage = root / "business-stage"
    plan = assembly.stage(bundle, stage, "business-ci")
    private = root / "mm-private-binding"
    private.mkdir(mode=0o700)
    bound = root / "installed-n8n-private"
    bound.mkdir(mode=0o700)
    technical = stage / "technical"
    n8n_image = plan["companions"]["n8n"]["images"]["n8n-intake"]
    n8n_overlay = n8n_qualification.stage_overlay(technical, bound, n8n_image)
    glpi_port, mm_port = port_pair()
    env = dict(base_env, V3_N8N_INTAKE_TOKEN=secrets.token_hex(32),
               V3_N8N_ENCRYPTION_KEY=secrets.token_hex(32),
               GLPI_LAB_DB_PASSWORD=secrets.token_hex(24), GLPI_LAB_ROOT_PASSWORD=secrets.token_hex(24),
               GLPI_LAB_PORT=glpi_port, MM_DB_PASSWORD=secrets.token_hex(24),
               MM_LAB_PORT=mm_port, MM_LAB_BINDING_DIR=str(private))
    for k in ("V3_N8N_INTAKE_TOKEN", "V3_N8N_ENCRYPTION_KEY", "GLPI_LAB_DB_PASSWORD",
              "GLPI_LAB_ROOT_PASSWORD", "MM_DB_PASSWORD"):
        print("::add-mask::" + env[k], flush=True)
    names = {"technical":"v3-console-cold-ci", "glpi":"v3-glpi-startup-ci", "mattermost":"v3-mm-startup-ci"}
    commands = {key: project_cmd(names[key], [n8n_overlay if key=="technical" and f=="compose.n8n.yml" else stage / p["dir"] / f for f in p["compose"]], p["profiles"])
                for key, p in plan["projects"].items()}
    targets = {"technical":plan["companions"]["n8n"]["images"],
               "glpi":plan["companions"]["glpi"]["images"],
               "mattermost":plan["companions"]["mattermost"]["images"]}
    original = json.loads((root / "receiver-proof/containers.json").read_text())
    pulled = {}
    for refs in targets.values():
        for ref in refs.values():
            if ref not in pulled:
                cold.docker("pull", "--platform", "linux/amd64", ref)
                info = json.loads(cold.docker("image", "inspect", ref))[0]
                require(info["Os"]=="linux" and info["Architecture"]=="amd64"
                        and ref in info["RepoDigests"], "addon image digest")
                pulled[ref] = info["Id"]
    checked = {}
    try:
        for key, cmd in commands.items():
            cfg = json.loads(run(cmd, env, "config", "--format", "json"))
            expected = set(targets[key]) | (cold.SERVICES if key == "technical" else set())
            require(set(cfg["services"])==expected and cfg["networks"]["backend"]["internal"], "service topology")
            for service, ref in targets[key].items():
                row = cfg["services"][service]
                require(row["image"]==ref and row["pull_policy"]=="never" and "build" not in row
                        and not row.get("privileged") and not row.get("network_mode"), "addon config")
                require(all(p.get("host_ip")=="127.0.0.1" for p in row.get("ports", [])), "addon bind")
            if key == "technical":
                run(cmd, env, "up", "-d", "--no-deps", "--no-build", "--pull", "never", *targets[key])
            else:
                run(cmd, env, "up", "-d", "--no-build", "--pull", "never", *targets[key])
            for service,ref in targets[key].items():
                cid = run(cmd, env, "ps", "-q", service)
                info = json.loads(cold.docker("inspect", cid))[0]
                require(info["State"]["Running"] and info["Image"]==pulled[ref]
                        and info["Config"]["Labels"]["com.docker.compose.project"]==names[key], "addon instance")
                require(set(info["NetworkSettings"]["Networks"])==
                        {names[key]+"_"+n for n in cfg["services"][service]["networks"]}, "addon network identity")
                require(not info["HostConfig"]["Privileged"]
                        and all(p["HostIp"]=="127.0.0.1" for group in
                                (info["HostConfig"]["PortBindings"] or {}).values() for p in group), "runtime fence")
                if key=="technical":
                    env_names = {x.split("=",1)[0] for x in info["Config"]["Env"]}
                    require(set(cfg["services"][service]["networks"])=={"n8n_integration"} and cfg["networks"]["n8n_integration"]["internal"]
                            and not info["HostConfig"]["PortBindings"] and "V3_LAB_TOKEN" not in env_names
                            and (service!="n8n" or "V3_N8N_INTAKE_TOKEN" not in env_names), "private n8n runtime fence")
                checked[key+"/"+service] = cid
        wait(lambda: bool(cold.get("http://127.0.0.1:"+mm_port, "/api/v4/system/ping")), "Mattermost")
        # A redirect from the GLPI installation landing page is a readiness
        # signal only after the actual local database bootstrap file exists.
        wait(lambda: run(commands["glpi"], env, "exec", "-T", "glpi", "sh", "-c",
                         "test -f /var/glpi/config/config_db.php && printf ready")=="ready", "GLPI")
        js = "fetch('http://n8n-intake:8188/health').then(r=>{if(!r.ok)process.exit(1)}).catch(()=>process.exit(1))"
        wait(lambda: run(commands["technical"], env, "exec", "-T", "n8n", "node", "-e", js)=="", "n8n intake")
        for service, before in original.items():
            require(run(commands["technical"],env,"ps","-q",service)==before["container_id"], "base container changed")
        require(len(set(checked.values()))==7 and len(original)==13, "container count")
        receipt = {"classification":"V3_OCI_BUSINESS_STARTUP_ONLY","result":"PASS","receiver_daemon":daemon,
                   "technical_containers":13,"addon_containers":7,"technical_ids_unchanged":True,
                   "same_incident_qualified":False,"chatops_relay_started":False,
                   "workflow_imported":False,"execution_submitted":False,"production_authorized":False}
        cold.write(root / "receiver-proof/business-startup.json", receipt)
        print(json.dumps(receipt,sort_keys=True),flush=True)
        command = commands["technical"]
        receipt, binding = n8n_qualification.qualify(
            technical, bound, env, command, run, cold.docker,
            lambda: installed_incident(command,env,root,daemon),
            checked["technical/n8n-intake"], os.environ["GITHUB_SHA"], daemon)
        cold.write(root / "receiver-proof/installed-n8n.json", receipt)
        cold.write(root / "receiver-proof/installed-incident-binding.json", binding)
        print(json.dumps(binding,sort_keys=True),flush=True)
        project_glpi, glpi_recheck = glpi_qualification.qualify(binding,env,commands["glpi"],run,wait,daemon)
        cold.write(root / "receiver-proof/installed-glpi.json", project_glpi)
        print(json.dumps(project_glpi,sort_keys=True),flush=True)
        if os.environ.get("V3_CAPTURE_INSTALLED_GLPI") == "1":
            capture = Path(__file__).resolve().parents[1] / "multiconsole/glpi-capture.py"
            runpy.run_path(str(capture))["capture"](
                project_glpi,int(glpi_port),root / "receiver-captures/glpi",installed=True,recheck=glpi_recheck)
    finally:
        for key, cmd in reversed(list(commands.items())):
            try: run(cmd, env, "stop", *targets[key], timeout=120)
            except (OSError, RuntimeError, subprocess.TimeoutExpired): pass

if __name__ == "__main__":
    cold.main(allowed_ref=BRANCH, on_started=on_started)
