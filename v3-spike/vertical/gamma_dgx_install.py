"""Host-side replacement of the rootless LAB GAMMA service only."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time

from dgx_gamma_trial import CONTAINER, api, catalogue, require, trial

OLD = CONTAINER + "-before-dgx"
LABEL = "aiops.gamma.dgx.revision"
HERE = Path(__file__).resolve().parent


def docker(*args, env=None):
    return subprocess.check_output(["docker", "--context", "rootless", *args],
                                   text=True, env=env).strip()


def inspect(name):
    return json.loads(docker("container", "inspect", name))[0]


def diagnostics():
    logs = subprocess.run(["docker", "--context", "rootless", "logs", "--tail", "60", CONTAINER],
                          capture_output=True, text=True)
    for line in (logs.stdout + logs.stderr).splitlines():
        if re.fullmatch(r"GAMMA_(REQUEST_UNVERIFIED|RELAY_FAILURE|RELAY) [A-Za-z0-9_. /-]{1,160}", line):
            print(line, flush=True)


def snapshot():
    # Keep mutable worktrees out of the running service. Export committed files only.
    def git(*args):
        return subprocess.check_output(["git", "-C", str(HERE), *args])
    sha = git("rev-parse", "HEAD").decode().strip()
    require(re.fullmatch("[a-f0-9]{40}", sha), "invalid checkout")
    parent = Path.home()/".local/share/aiops-gamma-dgx"
    parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    folder = Path(tempfile.mkdtemp(prefix=sha[:12]+"-", dir=parent))
    # Bind mounts are traversed by UID 1000 inside rootless Docker.
    folder.chmod(0o755)
    names = """ai_runtime.py ai_invocation_ledger.py dgx_deadline.py dgx_circuit_breaker.py
        dgx_fallback_router.py dual_model_advisory.py rag_model_advisory.py gamma_ai_telemetry.py
        learned_decision_projection.py learned_rag_references.py historical_rag_context.py
        autonomous_resolution_memory.py historical_analyst_critic.py http_demo.py
        enterprise_context.py enterprise_correlation.py enterprise_historical_correlation.py
        enterprise_scenarios.py lab_context.py ingestion_demo.py ingestion_store.py
        core_ingest.py core_read.py bounded_http_transport.py evidence_retrieval.py""".split()
    for name in [n for n in names if n.endswith(".py")] + ["../kit/gamma-container.py","operator.html"]:
        dest = folder/Path(name).name
        dest.write_bytes(git("show", sha+":v3-spike/"+("kit/gamma-container.py" if name.startswith("../") else "vertical/"+name)))
        dest.chmod(0o444)
    return sha, folder


def restore():
    current = inspect(CONTAINER)
    previous = inspect((current["Config"]["Labels"] or {}).get(LABEL+".previous",OLD))
    require(not previous["State"]["Running"], "previous GAMMA already running")
    require(current["Config"]["Labels"].get(LABEL), "not a DGX replacement")
    docker("stop", current["Id"])
    failed = CONTAINER+"-dgx-stopped-"+current["Id"][:12]
    docker("rename", current["Id"], failed)
    docker("rename", previous["Id"], CONTAINER)
    policy = (current["Config"]["Labels"] or {}).get(LABEL+".restart", "no")
    docker("update", "--restart", policy, previous["Id"])
    docker("start", previous["Id"])
    print("GAMMA restored. LAB records retained.")


def activate(upgrade=False):
    before = inspect(CONTAINER)
    config, host = before["Config"], before["HostConfig"]
    require(before["State"]["Running"], "GAMMA is not running")
    installed = (config.get("Labels") or {}).get(LABEL)
    backup = OLD
    if upgrade:
        require(installed, "DGX installation required")
        backup = CONTAINER+"-previous-"+before["Id"][:12]
    if installed and not upgrade:
        print("Already installed", config["Labels"][LABEL])
        return
    require(not host["AutoRemove"] and not host["Privileged"], "unexpected GAMMA lifecycle")
    env = dict(item.split("=", 1) for item in config["Env"])
    require(env.get("AIOPS_V3_GAMMA_CONTAINER_LAB") == "1"
            and env.get("AIOPS_V3_GAMMA_HISTORY_LAB","0") == "0"
            and re.fullmatch("[0-9a-f]{64}", env.get("AIOPS_INTERNAL_TOKEN","")), "unexpected LAB profile")
    require(before["NetworkSettings"]["Ports"].get("18080/tcp") ==
            [{"HostIp":"127.0.0.1","HostPort":"18080"}], "expected loopback GAMMA")
    mounts = before["Mounts"]
    if upgrade:
        base = (Path.home()/".local/share/aiops-gamma-dgx").resolve()
        for m in mounts:
            if m["Type"]=="bind":
                require(not m["RW"] and Path(m["Source"]).resolve().is_relative_to(base)
                        and (m["Destination"].startswith("/lab/vertical/") or
                             m["Destination"]=="/lab/gamma-container.py"), "unexpected bind mount")
        mounts = [m for m in mounts if m["Type"]!="bind"]
    mounts = [m for m in mounts if m["Type"]!="tmpfs"]
    require(len(mounts)==1 and mounts[0]["Type"]=="volume" and mounts[0]["Destination"]=="/audit"
            and mounts[0]["RW"], "expected dedicated audit volume")
    networks = list(before["NetworkSettings"]["Networks"])
    require(networks and not set(networks)&{"host","none","bridge"}, "expected private LAB networks")
    sha, folder = snapshot()
    if installed == sha:
        print("GAMMA already current", sha)
        return
    policy = host["RestartPolicy"]["Name"] or "no"
    if policy == "on-failure" and host["RestartPolicy"]["MaximumRetryCount"]:
        policy += ":"+str(host["RestartPolicy"]["MaximumRetryCount"])
    args = ["create","--pull=never","--name",CONTAINER+"-dgx-next","--label",LABEL+"="+sha,"--label",LABEL+".previous="+backup,
            "--read-only","--user","1000:1000","--cap-drop=ALL","--security-opt=no-new-privileges",
            "--tmpfs","/tmp:rw,noexec,nosuid,nodev,size=64m,mode=1777","--network",networks[0],
            "--publish","127.0.0.1:18080:18080","--mount","type=volume,src="+mounts[0]["Name"]+",dst=/audit",
            "--restart",policy,"--label",LABEL+".restart="+policy]
    for file in sorted(folder.iterdir()):
        dest = "/lab/gamma-container.py" if file.name=="gamma-container.py" else "/lab/vertical/"+file.name
        args += ["--mount", "type=bind,src="+str(file)+",dst="+dest+",readonly"]
    for key in ("Memory","PidsLimit","NanoCpus"):
        value = host.get(key)
        if value and value > 0:
            args += [{"Memory":"--memory","PidsLimit":"--pids-limit","NanoCpus":"--cpus"}[key],
                     str(value/1e9 if key=="NanoCpus" else value)]
    for key in env:
        if key.startswith("AIOPS_") or key in ("NO_PROXY","no_proxy","PYTHONPATH"):
            args += ["-e", key]
    env.update(AIOPS_V3_GAMMA_DGX_LAB="1", AIOPS_V3_GAMMA_DGX_FALLBACK_LAB="1")
    args += ["-e","AIOPS_V3_GAMMA_DGX_LAB=1","-e","AIOPS_V3_GAMMA_DGX_FALLBACK_LAB=1",
             "--entrypoint","python",before["Image"],"-B","/lab/gamma-container.py"]
    child = docker(*args, env={**os.environ, **{k:v for k,v in env.items()
                   if k.startswith("AIOPS_") or k in ("NO_PROXY","no_proxy","PYTHONPATH")}})
    renamed = False
    try:
        for network in networks[1:]:
            docker("network", "connect", network, child)
        docker("rename", before["Id"], backup)
        renamed = True
        if policy != "no":docker("update","--restart","no",before["Id"])
        docker("stop", before["Id"])
        docker("rename", child, CONTAINER)
        docker("start", child)
        for _ in range(30):
            try:
                status = api("ai-runtime/status")
                if status["enabled"] is True and status["operational_decision"]=="DENY":
                    catalogue()
                    print("GAMMA DGX active", sha, flush=True)
                    return
            except (OSError, KeyError):
                pass
            time.sleep(1)
        raise RuntimeError("GAMMA startup incomplete")
    except BaseException:
        if renamed:
            try:diagnostics()
            except OSError:pass
        docker("rm","-f",child)
        if renamed:
            docker("rename",before["Id"],CONTAINER)
            if policy != "no":docker("update","--restart",policy,before["Id"])
            docker("start",before["Id"])
        raise


class LiveRuntime:
    def execute(self, load):
        history = load()
        ids = history["run_ids"]
        result = api("enterprise-correlation/ai-review", {"run_ids":ids,"window_seconds":120})
        require(result["run_ids"]==ids and result["production_authorized"] is False
                and result["operational_decision"]=="DENY", "review scope")
        self.ids = ids
        self.ledger = self
        return result

    def read_decision(self, review_id):
        return api("ai-decision", {"run_ids": self.ids, "review_id": review_id})


def readback(review_id):
    """Read the exact persisted scenario pair without publishing or invoking models."""
    from dgx_gamma_trial import scenarios, ingest, digest
    known = catalogue()
    keys = ["INC-CI-INGEST-" + digest(ingest(batch)["incidents"][0])[:32]
            for batch in scenarios()]
    require(all(key in known for key in keys), "scenario pair absent from catalogue")
    ids = sorted(known[key] for key in keys)
    require(len(set(ids)) == 2, "ambiguous scenario pair")
    report = api("ai-telemetry", {"run_ids":ids})
    require(report["classification"] == "SYNTHETIC_GAMMA_AI_TELEMETRY_E26"
            and report["run_ids"] == ids and report["production_authorized"] is False
            and report["operational_decision"] == "DENY", "telemetry scope")
    rows = [r for r in report["reviews"] if r["run_ids"] == ids
            and (review_id is None or r["review_id"] == review_id)]
    require(rows, "no matching review")
    row = max(rows, key=lambda r: (r["recorded_at"],r["review_id"]))
    data = api("ai-decision", {"run_ids":ids, "review_id":row["review_id"]})
    decision = data["decision"]
    require(data["classification"] == "SYNTHETIC_GAMMA_AI_DECISION_READBACK"
            and data["inference_performed"] is False and digest(decision) == data["decision_sha256"]
            and data["review_id"] == decision["review_id"] == row["review_id"]
            and data["run_ids"] == decision["run_ids"] == ids
            and data["receipt_sha256"] == decision["receipt_sha256"] == row["receipt_sha256"]
            and decision["context_sha256"] == row["context_sha256"]
            and decision["state"] == row["state"]
            and all(obj["production_authorized"] is False and obj["action_authorized"] is False
                    and obj["operational_decision"] == "DENY" for obj in (data,decision)),
            "unverified stored decision")
    print("GAMMA", row["review_id"], row["recorded_at"], row["state"], "DENY")
    print("Runs", *ids)
    for role in ("analyst","critic"):
        print(role.upper(), (decision[role] or {}).get("verdict","UNKNOWN"))
    print("Evidence", len(decision["observed_evidence"]), "Learn references",
          len(decision.get("learned_references", [])))
    print("Receipt SHA256", row["receipt_sha256"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["install","restore","publish","integrate","readback","upgrade"])
    parser.add_argument("--review-id")
    args = parser.parse_args()
    action = args.action
    if args.review_id is not None and action != "readback":
        parser.error("--review-id requires readback")
    if action=="readback":
        readback(args.review_id)
    elif action=="upgrade":
        activate(upgrade=True)
    elif action=="restore":
        restore()
    else:
        if action=="install":
            activate()
        try:
            require(api("ai-runtime/status")["enabled"] is True, "runtime disabled")
            if action=="integrate":
                from gamma_twin_lab import integrate
                integrate(docker, inspect)
            trial(LiveRuntime(), True, server_pair=True)
        except Exception:
            diagnostics()
            raise
