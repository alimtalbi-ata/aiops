"""Read-only E17 Temporal history using a disposable pinned image reader.

Only attach timeout permits one retry, after successful cleanup. Never submit
a workflow, run a Worker, restore state or retry a semantic error.
"""
import json
import re
import subprocess

def require(ok,message):
    if not ok:raise ValueError(message)

def read_history(docker,run,bom,project,probe,report):
    temporal=run("ps","-q","temporal").decode().strip()
    require(re.fullmatch(r"[a-f0-9]{12,64}",temporal),"invalid Temporal identity")
    def network():
        server=json.loads(docker("inspect","--type","container",temporal))[0]
        require(server["State"]["Running"] is True and server["State"]["Health"]["Status"]=="healthy"
                and server["Image"]==bom["images"]["temporal"]["engine_image_id"]
                and server["Config"]["Labels"]["com.docker.compose.project"]==project,
                "Temporal server unavailable")
        networks=server["NetworkSettings"]["Networks"]
        require(len(networks)==1,"unexpected Temporal network")
        name=next(iter(networks))
        info=json.loads(docker("network","inspect",name))[0]
        require(info["Internal"] is True and info["Labels"]["com.docker.compose.project"]==project,
                "unconfined history network")
        return name
    worker=bom["images"]["worker"]
    require(re.fullmatch(r"127\.0\.0\.1:15080/aiops-v3/worker@sha256:[a-f0-9]{64}",worker["reference"]),
            "unverified Worker image")
    for attempt in (1,2):
        net=network()
        reader=docker("create","-i","--pull","never","--network",net,
                      "--label","com.docker.compose.project="+project,
                      "--user","1000:1000","--read-only","--tmpfs","/tmp:mode=1777",
                      "--cap-drop","ALL","--security-opt","no-new-privileges",
                      "--env","AIOPS_V3_BOUNDARY=1","--env","TEMPORAL_ADDRESS=temporal:7233",
                      "--env","PYTHONDONTWRITEBYTECODE=1","--entrypoint","python",
                      worker["reference"],"-c",probe.decode(),timeout=30).decode().strip()
        require(re.fullmatch(r"[a-f0-9]{64}",reader),"invalid history reader ID")
        timed_out=False
        try:
            info=json.loads(docker("inspect","--type","container",reader))[0]
            require(info["Image"]==worker["engine_image_id"]
                    and not info["HostConfig"]["PortBindings"] and not info["Mounts"]
                    and set(info["NetworkSettings"]["Networks"])=={net}
                    and info["Config"]["Entrypoint"]==["python"],
                    "history reader not isolated")
            try:
                raw=docker("start","-a","-i",reader,data=report,timeout=60)
            except subprocess.TimeoutExpired:
                timed_out=True
                print(json.dumps({"classification":"V3_E17_HISTORY_READER_TIMEOUT",
                                  "attempt":attempt,"retry_permitted":attempt==1,
                                  "production_authorized":False}),flush=True)
                if attempt==2:raise
            else:
                result=json.loads(raw)
                expected=json.loads(report)
                require(result["classification"]=="V3_E17_TEMPORAL_HISTORY_PROJECTION"
                        and result["workflow_id"]==expected["workflow_id"]
                        and result["action_receipt_sha256"]==expected["action_receipt_sha256"]
                        and result["activity_attempt"]==1 and result["production_authorized"] is False,
                        "unverified history result")
                return raw
        finally:
            docker("rm","-f",reader,timeout=30)
        require(timed_out,"unexpected history reader state")
    raise ValueError("history readback unavailable")
