"""Pinned CPU model services, prepared before the one Storage observation.
Reuse the qualified Ollama engine and model fingerprints, isolated from the
product backend. Only fixed LAB loopback model ports are published.
"""
import json
import socket
from model_attestation import IMAGE,SPECS,attest
from runtime_payload import require

PORTS=(18134,18135)
NAMES=("v3-storage-ai-a","v3-storage-ai-c")

def verify_models(docker,net,daemon,pinned):
    require(docker("info","--format","{{.ID}}")==daemon,"foreign model daemon")
    for name,port,identity in zip(NAMES,PORTS,pinned):
        row,=json.loads(docker("inspect","--type","container",name))
        require(row["Id"]==identity["id"] and row["Image"]==identity["image_id"]
                and row["State"]["Running"] is True and row["HostConfig"]["Privileged"] is False
                and set(row["NetworkSettings"]["Networks"])=={"bridge"}
                and net not in row["NetworkSettings"]["Networks"]
                and row["HostConfig"]["PortBindings"]=={"11434/tcp":[{"HostIp":"127.0.0.1","HostPort":str(port)}]}
                and row["NetworkSettings"]["Ports"]["11434/tcp"]==row["HostConfig"]["PortBindings"]["11434/tcp"],
                "foreign model identity or binding")

def start_models(docker,net,daemon):
    low,high=map(int,open("/proc/sys/net/ipv4/ip_local_port_range").read().split())
    sockets=[]
    try:
        for port in PORTS:
            require(not low<=port<=high,"ephemeral model port")
            s=socket.socket();sockets.append(s);s.bind(("127.0.0.1",port))
    finally:
        for s in sockets:s.close()
    require(docker("info","--format","{{.ID}}")==daemon,"foreign daemon")
    docker("pull","--platform","linux/amd64",IMAGE,timeout=420)
    image,=json.loads(docker("image","inspect",IMAGE))
    require(IMAGE in image["RepoDigests"],"foreign model engine")
    identities=[]
    for name,port,(model,_) in zip(NAMES,PORTS,SPECS):
        cid=docker("run","-d","--name",name,"--network","bridge","--pull","never","--cap-drop","ALL",
            "--security-opt","no-new-privileges","-e","OLLAMA_NUM_PARALLEL=1",
            "-e","OLLAMA_MAX_LOADED_MODELS=1","-e","OLLAMA_CONTEXT_LENGTH=4096",
            "-p",f"127.0.0.1:{port}:11434",IMAGE)
        identities.append({"id":cid,"image_id":image["Id"]})
        # Same bounded preparation as the proven E32 model pair. Never retry inference.
        import time
        import subprocess
        for i in range(60):
            try:docker("exec",name,"ollama","list",timeout=5);break
            except subprocess.SubprocessError:
                if i==59:raise
                time.sleep(1)
        docker("exec",name,"ollama","pull",model,timeout=420)
        docker("exec",name,"ollama","run",model,"Reply with OK only.",timeout=120)
    verify_models(docker,net,daemon,identities)
    for port,spec in zip(PORTS,SPECS):attest(port,*spec)
    return identities
