"""Private host-side NovaShop owner for the disposable native LAB.
Only the dedicated owner process can access Docker. The HTTP boundary uses
a Unix socket of its own, NOT the Docker socket. No TCP listener or generic
command endpoint. Deployment must provision the private relay separately.
"""
from contextlib import closing
from copy import deepcopy
from http.server import BaseHTTPRequestHandler
import hmac
import json
import os
from pathlib import Path
import re
import socketserver
import stat
from enterprise_context import digest
from novashop_owner_effect import apply_owner_effect

PREFIX="/internal/novashop-redis/"
DENY={"operational_decision":"DENY","production_authorized":False}

def match(v,p):
    return isinstance(v,str) and re.fullmatch(p,v) is not None

def checked_tokens(tokens):
    if (set(tokens)!={"context","read","action"} or len(set(tokens.values()))!=3
        or not all(match(t,r"[a-f0-9]{64}") for t in tokens.values())):
        raise ValueError("distinct owner roles required")
    return dict(tokens)

class NativeOwner:
    def __init__(self,*,tokens,load,read_target,read_policy,connect,inspect_service,docker):
        if os.environ.get("GITHUB_ACTIONS")!="true" or os.environ.get("RUNNER_ENVIRONMENT")!="github-hosted":
            raise ValueError("native owner restricted to disposable hosted LAB")
        self.tokens=checked_tokens(tokens)
        self.load=load; self.read_target=read_target; self.read_policy=read_policy
        self.connect=connect; self.inspect_service=inspect_service; self.docker=docker
        if not all(callable(f) for f in (load,read_target,read_policy,connect,inspect_service,docker)):
            raise ValueError("owner readers required")

    def read_effect(self,aid):
        if not match(aid,r"LAB-[a-f0-9]{32}"):raise ValueError("invalid effect identity")
        with closing(self.connect()) as db:
            row=db.execute("SELECT payload,payload_hash,target_key FROM novashop_owner_effects WHERE admission_id=?",(aid,)).fetchone()
        if row is None or row[0] is None:raise ValueError("effect absent or incomplete")
        r=json.loads(row[0])
        if (digest(r)!=row[1] or r["admission_id"]!=aid or r["classification"]!="NOVASHOP_NATIVE_OWNER_EFFECT"
            or row[2]!=digest([r["service_id"],r["version_before"]])
            or r["target_id"]!=row[2][:32] or r["production_authorized"] is not False):
            raise ValueError("unverified owner effect")
        return {"record":r,"effect_sha256":row[1]}

    def dispatch(self,method,path,authorization,raw):
        role=None; ident=None
        if method=="GET" and path==PREFIX+"target":role="context"
        elif method=="GET" and path.startswith(PREFIX+"admission-input/"):
            role="context";ident=path[len(PREFIX+"admission-input/"):]
            if not match(ident,r"NRI-[a-f0-9]{32}"):return 422,DENY.copy()
        elif method=="GET" and path.startswith(PREFIX+"receipt/"):
            role="read";ident=path[len(PREFIX+"receipt/"):]
            if not match(ident,r"LAB-[a-f0-9]{32}"):return 422,DENY.copy()
        elif method=="POST" and path==PREFIX+"restore":role="action"
        else:return 404,DENY.copy()
        if not isinstance(authorization,str) or not hmac.compare_digest(authorization,"Bearer "+self.tokens[role]):
            return 401,DENY.copy()
        try:
            if method=="GET":
                if raw!=b"":return 422,DENY.copy()
                if role=="read":return 200,self.read_effect(ident)
                if ident is None:return 200,self.read_target()
                b=deepcopy(self.load(ident))
                if b["ledger"]["review_id"]!=ident or b["candidate"]["target"]!=self.read_target():
                    raise ValueError("foreign or changed owner context")
                return 200,b
            if type(raw) is not bytes or not 0<len(raw)<=4096:return 422,DENY.copy()
            def pairs(items):
                data={}
                for k,v in items:
                    if k in data:raise ValueError("duplicate key")
                    data[k]=v
                return data
            d=json.loads(raw,object_pairs_hook=pairs)
            if (type(d) is not dict or set(d)!={"admission_id","admission_sha256","workflow_id","temporal_run_id"}
                or not match(d["admission_id"],r"LAB-[a-f0-9]{32}")
                or not match(d["admission_sha256"],r"[a-f0-9]{64}")
                or not match(d["workflow_id"],r"RUN-[A-F0-9]{16}")
                or not match(d["temporal_run_id"],r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}")):
                return 422,DENY.copy()
            aid=d["admission_id"]
            saved=self.read_policy(aid); record=saved["record"]; binding=record["binding"]
            if (saved["admission_sha256"]!=d["admission_sha256"] or digest(record)!=d["admission_sha256"]
                or record["admission_id"]!=aid or binding["workflow_id"]!=d["workflow_id"]
                or saved["consumed_at"] is None or binding["profile"]!="NOVASHOP_REDIS_SWARM_LAB_V1"):
                raise ValueError("unconsumed or foreign native Policy receipt")
            bundle=deepcopy(self.load(binding["review_id"]))
            if bundle["candidate"]["run_id"]!=d["workflow_id"]:raise ValueError("foreign owner Run")
            # Policy is read again by the existing fence immediately before the versioned effect.
            result=apply_owner_effect(self.connect,{"admission_id":aid,"admission_sha256":d["admission_sha256"]},
                bundle["candidate"],bundle["ledger"],bundle["renewal"],self.read_policy,self.read_target,
                self.inspect_service,self.docker,temporal_run_id=d["temporal_run_id"])
            if self.read_effect(aid)!=result:raise ValueError("effect persistence mismatch")
            return 200,result
        except Exception:return 409,DENY.copy()

def unix_server(path,owner):
    path=Path(path)
    parent=path.parent
    info=parent.lstat()
    if (not path.is_absolute() or parent.resolve()!=parent or not stat.S_ISDIR(info.st_mode)
        or info.st_uid!=os.getuid() or info.st_mode&0o007 or path.exists() or path.is_symlink()):
        raise ValueError("fresh private owner socket directory required")
    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            self.request.settimeout(5)
            super().setup()
        def log_message(self,*args):pass
        def do_GET(self):self.handle_request("GET")
        def do_POST(self):self.handle_request("POST")
        def handle_request(self,method):
            try:
                lengths=self.headers.get_all("Content-Length",[])
                auth=self.headers.get_all("Authorization",[])
                if self.headers.get("Transfer-Encoding") is not None or len(lengths)>1 or len(auth)!=1:
                    raise ValueError("invalid framing")
                n=int(lengths[0]) if lengths else 0
                if not 0<=n<=4096 or (method=="GET" and n):raise ValueError("invalid body")
                raw=self.rfile.read(n)
                if len(raw)!=n:raise ValueError("short body")
                status,result=owner.dispatch(method,self.path,auth[0],raw)
            except Exception:status,result=422,DENY.copy()
            body=json.dumps(result,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
            if len(body)>65536:status,body=409,json.dumps(DENY).encode()
            self.send_response(status);self.send_header("Content-Type","application/json")
            self.send_header("Content-Length",str(len(body)));self.send_header("Connection","close")
            self.end_headers();self.wfile.write(body);self.close_connection=True
    class Server(socketserver.ThreadingUnixStreamServer):
        daemon_threads=True
        def server_close(self):
            super().server_close()
            if path.exists() and stat.S_ISSOCK(path.lstat().st_mode):path.unlink()
    server=Server(str(path),Handler)
    path.chmod(0o660)
    return server
