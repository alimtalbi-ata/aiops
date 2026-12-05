"""One-shot synthetic demo handoff. No generic relay, measured admission or action route."""
import hmac
import hashlib
import json
import os
from pathlib import Path
import re
import socket
import socketserver
import sys
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, HTTPServer

ROUTE="/v3/lab/ingestion"
EVENT={"event_id":"DEMO1","family":"SYNTHETIC_LATENCY_DEMO","synthetic":True,"tenant":"synthetic-demo"}
E12_EVENT={"event_id":"E12CAMPAIGN1","family":"E12_MODELED_CAMPAIGN","synthetic":True,"tenant":"synthetic-demo"}

def e12_mode():
    value=os.environ.get("V3_N8N_BOUND_E12","0")
    require(value in ("0","1"))
    return value=="1"


def require(ok):
    if not ok:
        raise ValueError("unverified demo handoff")


def unique(pairs):
    out={}
    for k,v in pairs:
        require(k not in out)
        out[k]=v
    return out


class UnixConnection(HTTPConnection):
    def connect(self):
        self.sock=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect("/binding/ingestion.sock")


def forward(raw, token):
    conn=UnixConnection("localhost",timeout=240 if e12_mode() else 75)
    try:
        conn.request("POST",ROUTE,raw,{"Content-Type":"application/json","Authorization":"Bearer "+token})
        response=conn.getresponse()
        data=response.read(8193)
        require(len(data)<=8192 and response.status in (200,409,503))
        obj=json.loads(data)
        require(obj["production_authorized"] is False)
        return response.status,obj
    finally:
        conn.close()


def handler(token, admit, callback=False):
    require(re.fullmatch(r"[a-f0-9]{64}",token))
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):
            pass
        def reply(self,status,obj):
            raw=json.dumps(obj,sort_keys=True,separators=(",",":")).encode()
            self.send_response(status)
            self.send_header("Content-Type","application/json")
            self.send_header("Content-Length",str(len(raw)))
            self.send_header("Cache-Control","no-store")
            self.end_headers()
            self.wfile.write(raw)
        def do_GET(self):
            if callback and self.path=="/health":
                self.reply(200,{"status":"ok","production_authorized":False})
            else:
                self.reply(403,{"production_authorized":False})
        def do_POST(self):
            self.connection.settimeout(10)
            auth=self.headers.get_all("Authorization")
            if self.path!=ROUTE or not auth or len(auth)!=1 or not hmac.compare_digest(auth[0],"Bearer "+token):
                self.reply(403,{"production_authorized":False})
                return
            try:
                require(self.headers.get_all("Content-Type")==["application/json"])
                require(self.headers.get_all("Transfer-Encoding") is None)
                lengths=self.headers.get_all("Content-Length")
                require(lengths and len(lengths)==1 and re.fullmatch(r"[1-9][0-9]{0,3}",lengths[0]))
                size=int(lengths[0])
                require(size<=4096)
                raw=self.rfile.read(size)
                obj=json.loads(raw,object_pairs_hook=unique)
                require(len(raw)==size and type(obj) is dict and obj==(E12_EVENT if e12_mode() else EVENT) and obj["synthetic"] is True)
            except Exception:
                self.reply(400,{"production_authorized":False})
                return
            try:
                status,result=admit(raw,token)
            except Exception:
                status,result=503,{"state":"UNKNOWN_BLOCKED","production_authorized":False}
            self.reply(status,result)
            if callback and status==200:
                print("V3_BOUND_N8N_RECEIPT "+json.dumps(result,sort_keys=True),flush=True)
    return Handler


def host(token):
    from importlib import import_module
    from core_ingest import create_and_persist
    from lab_context import dynamic_context
    binding_api=import_module("incident-binding")
    require(os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted"
            and os.environ.get("GITHUB_REF_NAME")=="v3-spike/po-shared-runtime-20261204"
            and os.environ.get("V3_SHARED_BASE")=="1" and os.getuid()!=0)
    root=Path(os.environ["V3_BOUND_RELAY_DIR"])
    require(root==Path(os.environ["RUNNER_TEMP"])/"bound-n8n-private" and root.resolve()==root
            and root.stat().st_uid==os.getuid() and not root.stat().st_mode & 0o077)
    out=Path(os.environ["V3_SHARED_ROOT"])
    require(out==Path(os.environ["RUNNER_TEMP"])/"v3-shared-proof" and out.resolve()==out
            and out.stat().st_uid==os.getuid() and not out.stat().st_mode & 0o077)
    sha=os.environ["GITHUB_SHA"]
    require(re.fullmatch(r"[a-f0-9]{40}",sha) and (out/"source-sha").read_text().strip()==sha)
    core_token=os.environ["V3_LAB_TOKEN"]
    require(re.fullmatch(r"[a-f0-9]{64}",core_token) and token!=core_token)
    def port(key):
        p=int(os.environ[key])
        require(1024<=p<=65535 and p not in (7770,7777,7790))
        return p
    def admit(_raw,_token):
        # A lost response or partial write never authorizes another publication.
        # This is a one-shot disposable CI fixture, not a restored collector authority.
        try:
            fd=os.open(root/"attempt",os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW,0o600)
        except FileExistsError:
            return 409,{"state":"ALREADY_ATTEMPTED","production_authorized":False}
        with os.fdopen(fd,"w") as f:
            f.write("PENDING\n")
            f.flush()
            os.fsync(f.fileno())
        if e12_mode():
            # The existing campaign owns the clock, the publication and the readback.
            # No request-supplied URL, tick, resource or action is accepted.
            seed=import_module("seed-existing-episodes")
            target=Path(os.environ["RUNNER_TEMP"])/"v3-observability/e12-cases.json"
            require(target.parent.is_dir() and not target.exists() and not target.is_symlink())
            gamma=seed.endpoint(os.environ["V3_N8N_E12_GAMMA"])
            prom=seed.endpoint(os.environ["V3_N8N_E12_PROM"])
            require(gamma!=prom)
            seed.run(gamma,prom,target)
            raw=target.read_bytes()
            require(len(raw)<=65536)
            m=json.loads(raw)
            require(m["classification"]=="V3_E12_CANONICAL_MODELED_CASE_PROJECTION"
                    and m["source_sha"]==sha and m["production_authorized"] is False
                    and m["operational_decision"]=="DENY" and len(m["cases"])==16)
            refs=[e["evidence_id"] for c in m["cases"] for e in c["evidence"]]
            require(len(refs)==len(set(refs))==64)
            return 200,{"classification":"V3_N8N_E12_CANONICAL_CAMPAIGN_HANDOFF",
                        "source_sha":sha,"manifest_sha256":hashlib.sha256(raw).hexdigest(),
                        "run_ids":sorted(c["run_id"] for c in m["cases"]),"evidence_count":64,
                        "model_generated":True,"execution_submitted":False,"production_authorized":False}
        records=[dict(id="bound-n8n-demo-"+phase,kind="metric",source="synthetic-bound-n8n",
            resource="NODE-CI-ROOT",severity="critical",tenant="synthetic-demo",synthetic=True,
            observation={"metric":"latency_ms","phase":phase,"value":value})
            for phase,value in (("baseline",40),("incident",160))]
        r=create_and_persist(records,port("CORE_PORT"),core_token,port("EVIDENCE_PORT"))
        run=r["core"]["run"]
        binding=binding_api.validate({"classification":"V3_BOUND_INGESTION_DEMO","source_sha":sha,
            "run_id":run["run_id"],"incident_id":run["incident_id"],"root":"NODE-CI-ROOT",
            "evidence":r["stored_evidence"],"production_authorized":False},sha)
        core,details=dynamic_context(port("CORE_PORT"),core_token,run["run_id"],port("TWIN_PORT"),
                                     port("EVIDENCE_PORT"),binding["root"])
        binding_api.verify_context(binding,core,details)
        with (out/"incident-binding.json").open("x") as f:
            json.dump(binding,f,sort_keys=True)
            f.flush()
            os.fsync(f.fileno())
        return 200,{"classification":"V3_N8N_CANONICAL_INGESTION_HANDOFF","source_sha":sha,
            "run_id":run["run_id"],"incident_id":run["incident_id"],"evidence":binding["evidence"],
            "core_status":run["status"],"execution_submitted":False,"production_authorized":False}
    sock=root/"ingestion.sock"
    with socketserver.UnixStreamServer(str(sock),handler(token,admit)) as server:
        sock.chmod(0o600)
        server.serve_forever()


if __name__=="__main__":
    token=os.environ["V3_N8N_INTAKE_TOKEN"]
    require(re.fullmatch(r"[a-f0-9]{64}",token))
    if sys.argv[1:]==["host"]:
        host(token)
    elif sys.argv[1:]==["callback"]:
        require(os.environ.get("AIOPS_V3_BOUND_N8N_LAB")=="1" and "V3_LAB_TOKEN" not in os.environ)
        HTTPServer(("0.0.0.0",8188),handler(token,forward,callback=True)).serve_forever()
    else:
        raise ValueError("explicit mode required")
