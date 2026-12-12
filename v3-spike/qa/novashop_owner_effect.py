"""Fixed, version-fenced Redis restoration on the disposable hosted CI owner.
No container socket mount, public endpoint, arbitrary service, command or retry.
An ambiguous response remains an incomplete effect; the LAB operator cleans up.
"""
from copy import deepcopy
from contextlib import closing
import http.client
import json
import os
import re
import socket
import time
from enterprise_context import digest
from novashop_owner_fence import read_effect_fence

class LocalDockerConnection(http.client.HTTPConnection):
    def __init__(self,path,timeout):
        super().__init__("localhost",timeout=timeout)
        self.path=path
    def connect(self):
        self.sock=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(self.path)

def apply_owner_effect(connect,admission,candidate,ledger,renewal,read_policy,read_target,inspect_service,docker,*,temporal_run_id=None):
    if (os.environ.get("GITHUB_ACTIONS")!="true" or os.environ.get("RUNNER_ENVIRONMENT")!="github-hosted"
        or os.environ.get("DOCKER_HOST") or os.environ.get("DOCKER_CONTEXT")):
        raise ValueError("disposable local hosted CI required")
    context=docker("context","show")
    endpoint=json.loads(docker("context","inspect",context))[0]["Endpoints"]["docker"]["Host"]
    if endpoint not in ("unix:///var/run/docker.sock","unix:///run/docker.sock"):
        raise ValueError("unexpected local Docker owner socket")
    if docker("info","--format","{{.Swarm.ControlAvailable}}")!="true" or len(docker("node","ls","-q").splitlines())!=1:
        raise ValueError("single-node Swarm required")
    api=docker("version","--format","{{.Server.APIVersion}}")
    if not re.fullmatch(r"1\.[0-9]{2}",api):
        raise ValueError("unexpected Docker API version")
    if temporal_run_id is not None and not re.fullmatch(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}",temporal_run_id):
        raise ValueError("invalid native Temporal identity")
    aid=admission["admission_id"]; sha=admission["admission_sha256"]
    t=candidate["target"]; sid=t["service_id"]; version=t["service_version"]
    if not re.fullmatch(r"[a-z0-9]{25}",sid) or type(version) is not int or version<=0:
        raise ValueError("invalid owner service revision")
    with closing(connect()) as db,db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE IF NOT EXISTS novashop_owner_effects(admission_id TEXT PRIMARY KEY, target_key TEXT UNIQUE NOT NULL, payload TEXT, payload_hash TEXT)")
        db.execute("INSERT INTO novashop_owner_effects VALUES(?,?,NULL,NULL)",(aid,digest([sid,version])))
    fence=read_effect_fence(aid,sha,candidate,ledger,renewal,read_policy,read_target)
    row=inspect_service()
    spec=row["Spec"]
    if (row["ID"]!=sid or row["Version"]["Index"]!=version or digest(spec)!=t["spec_sha256"]
        or spec["Name"]!="novashop_redis" or spec["Labels"].get("com.docker.stack.namespace")!="novashop"
        or spec["Mode"]!={"Replicated":{"Replicas":0}}
        or spec["TaskTemplate"]["ContainerSpec"]["Image"]!=t["image"]):
        raise ValueError("owner service changed before effect")
    desired=deepcopy(spec)
    desired["Mode"]["Replicated"]["Replicas"]=1
    body=json.dumps(desired,separators=(",",":"),allow_nan=False).encode()
    if len(body)>65536: raise ValueError("oversized service specification")
    sent=time.time()
    remaining=fence["expires_at_unix"]-sent
    if not 0<remaining<=20: raise ValueError("expired owner effect fence")
    # Swarm compares the supplied service Version.Index atomically when updating.
    with closing(LocalDockerConnection(endpoint.removeprefix("unix://"),min(5,remaining))) as conn:
        conn.request("POST","/v"+api+"/services/"+sid+"/update?version="+str(version),body=body,
                     headers={"Content-Type":"application/json"})
        response=conn.getresponse()
        raw=response.read(65537)
        status=response.status
    if status!=200 or len(raw)>65536:
        raise ValueError("Swarm update rejected or ambiguous; never retry")
    after=inspect_service()
    if (after["ID"]!=sid or type(after["Version"]["Index"]) is not int
        or after["Version"]["Index"]<=version or after["Spec"]!=desired):
        raise ValueError("Swarm effect readback mismatch")
    result={"classification":"NOVASHOP_HOSTED_QA_OWNER_EFFECT",
            "admission_id":aid,"admission_sha256":sha,"run_id":candidate["run_id"],
            "fence":fence,"service_id":sid,"version_before":version,"version_after":after["Version"]["Index"],
            "spec_before_sha256":digest(spec),"spec_after_sha256":digest(after["Spec"]),
            "replicas_before":0,"replicas_after":1,"sent_at":sent,"http_status":status,
            "execution_status":"SWARM_UPDATE_READ_BACK","attempts":1,
            "temporal_worker_executed":False,"native_policy_service_admission":False,
            "aiops_verify_attested":False,"production_authorized":False,"operational_decision":"DENY"}
    if temporal_run_id is not None:
        result.update(classification="NOVASHOP_NATIVE_OWNER_EFFECT",temporal_run_id=temporal_run_id,
                      target_id=digest([sid,version])[:32],renewal_sha256=renewal["revalidation_sha256"],
                      temporal_worker_executed=False,native_policy_service_admission=True)
    sha_result=digest(result)
    with closing(connect()) as db,db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("UPDATE novashop_owner_effects SET payload=?,payload_hash=? WHERE admission_id=? AND payload IS NULL",
                      (json.dumps(result,sort_keys=True,separators=(",",":"),allow_nan=False),sha_result,aid)).rowcount!=1:
            raise ValueError("owner receipt commit conflict")
    return {"record":result,"effect_sha256":sha_result}
