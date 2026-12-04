"""Hosted rootless startup gate; no incident admission or ChatOps registration."""
from importlib import import_module
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import time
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

def run(cmd, env, *args, timeout=360):
    result = subprocess.run([*cmd, *args], env=env, stdout=subprocess.PIPE,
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

def on_started(bundle, base_env, daemon):
    root = cold.ROOT
    stage = root / "business-stage"
    plan = assembly.stage(bundle, stage, "business-ci")
    private = root / "mm-private-binding"
    private.mkdir(mode=0o700)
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
    commands = {key: project_cmd(names[key], [stage / p["dir"] / f for f in p["compose"]], p["profiles"])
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
    finally:
        for key, cmd in reversed(list(commands.items())):
            try: run(cmd, env, "stop", *targets[key], timeout=120)
            except (OSError, RuntimeError, subprocess.TimeoutExpired): pass

if __name__ == "__main__":
    cold.main(allowed_ref=BRANCH, on_started=on_started)
