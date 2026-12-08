"""Private E32 owner HTTP bridge for one deployment-bound LAB episode.

No admission issuance endpoint, arbitrary host, command, target selection,
automatic retry or Learn. The read and action credentials are distinct.
The default historical adapter remains local. The explicit cache mode reads\nan independently persisted Policy admission.
"""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler,HTTPServer
import hmac
from http.client import HTTPException
import ipaddress
import os
import socket
import json
import re
import sqlite3
import threading
from dependency_admission_journal import DependencyAdmissionJournal
from dependency_component_archive import digest,require
from worker.v3_dependency_transport import validate_dependency_args

@contextmanager
def dependency_owner_server(journal,*,action_token,read_token,enabled,internal_lab=False,
                            preflight_loader=None,review_id=None,cache_owner=None,policy_preflight_token=None):
    cache_mode=cache_owner is not None
    read_only=not cache_mode and preflight_loader is not None
    token_ok=lambda t:type(t) is str and re.fullmatch(r"[a-f0-9]{64}",t) is not None
    require(callable(enabled) and token_ok(read_token),"invalid private owner configuration")
    if cache_mode:
        from dependency_cache_policy_owner import CachePolicyOwner
        require(type(cache_owner) is CachePolicyOwner and journal is None
                and preflight_loader is None and review_id == cache_owner._review_id
                and re.fullmatch(r"PAI-[a-f0-9]{32}",review_id) is not None
                and token_ok(action_token) and token_ok(policy_preflight_token)
                and len({action_token,read_token,policy_preflight_token}) == 3
                and os.environ.get("AIOPS_V3_E32_CACHE_POLICY_OWNER") == "1"
                and os.environ.get("E32_OWNER_INTERNAL_LAB") == "1" and enabled() is True,
                "invalid independent cache owner configuration")
    else:
        require(policy_preflight_token is None,"unexpected Policy credential")
    if read_only:
        require(journal is None and action_token is None and callable(preflight_loader)
                and isinstance(review_id,str) and re.fullmatch(r"PAI-[a-f0-9]{32}",review_id) is not None,
                "read-only owner requires exactly one review with no action path")
    elif not cache_mode:
        require(type(journal) is DependencyAdmissionJournal and token_ok(action_token)
                and action_token!=read_token and review_id is None,"invalid private owner configuration")
    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            super().setup()
            self.connection.settimeout(3)
        def log_message(self,*args):pass
        def respond(self,status,result):
            raw=json.dumps(result,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
            self.send_response(status)
            self.send_header("Content-Type","application/json")
            if read_only or cache_mode:self.send_header("Cache-Control","no-store")
            self.send_header("Content-Length",str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
        def allowed(self,token):
            headers=self.headers.get_all("Authorization",[])
            return len(headers)==1 and headers[0].isascii() and hmac.compare_digest(headers[0],"Bearer "+token)
        def preflight(self,load):
            require(enabled() is True,"owner readback disabled")
            packet=load(review_id)
            require(type(packet) is dict and set(packet)=={"prepared","snapshot"},"unverified owner packet")
            p,s=packet["prepared"],packet["snapshot"]
            require(p["review_id"]==review_id and s["record"]["review_id"]==review_id
                    and p["operational_decision"]=="DENY" and type(p["max_attempts"]) is int
                    and p["max_attempts"]==0 and p["action_authorized"] is False
                    and p["production_authorized"] is False and len(json.dumps(packet,allow_nan=False).encode())<=65536,
                    "unverified owner scope")
            return packet
        def cache_get(self):
            if self.path=="/internal/dependency/preflight/"+review_id:
                if not self.allowed(policy_preflight_token):
                    return self.respond(401,{"detail":"unauthorized"})
                try:
                    return self.respond(200,self.preflight(cache_owner.preflight))
                except (ValueError,KeyError,TypeError,OSError,sqlite3.Error,HTTPException):
                    return self.respond(409,{"detail":"unverified owner preflight"})
            if not self.allowed(read_token):
                return self.respond(401,{"detail":"unauthorized"})
            match=re.fullmatch(r"/internal/e32-cache/(plan|receipt)/(LAB-[a-f0-9]{32})",self.path)
            if not match:
                return self.respond(404,{"detail":"unsupported"})
            phase,admission_id=match.groups()
            try:
                require(enabled() is True,"owner disabled")
                data=cache_owner.read_plan(admission_id) if phase=="plan" else cache_owner.read_completed(admission_id)
            except (ValueError,KeyError,TypeError,OSError,sqlite3.Error,HTTPException):
                return self.respond(409,{"detail":"unverified cache readback"})
            return self.respond(200,data)
        def do_GET(self):
            if cache_mode:
                return self.cache_get()
            if not self.allowed(read_token):
                return self.respond(401,{"detail":"unauthorized"})
            if read_only:
                if self.path!="/internal/dependency/preflight/"+review_id:
                    return self.respond(404,{"detail":"unsupported"})
                try:
                    packet=self.preflight(preflight_loader)
                except (ValueError,KeyError,TypeError,OSError,sqlite3.Error):
                    return self.respond(409,{"detail":"unverified owner preflight"})
                return self.respond(200,packet)
            match=re.fullmatch(r"/internal/dependency/(plan|consumed|receipt)/(LAB-[a-f0-9]{32})",self.path)
            if not match:return self.respond(404,{"detail":"unsupported"})
            phase,aid=match.groups()
            try:
                state=journal.read(aid)
                b=state["record"]["binding"]
                require(b["run_id"]==journal._run_id and b["review_id"]==journal._review_id,"foreign admission")
                if phase=="plan":
                    require(enabled() is True and state["consumed_at"] is None,"admission unavailable")
                    prepared=journal._prepare(b["review_id"])
                    require(digest(prepared)==b["plan_sha256"],"changed plan")
                    result={"prepared":prepared,"incident_type":b["incident_type"],"admission_sha256":state["admission_sha256"]}
                elif phase=="receipt":
                    result=journal.read_fixture_action(aid)
                else:
                    require(state["consumed_at"] is not None,"unconsumed admission")
                    result={"classification":"LAB_POLICY_ADMISSION_CONSUMED","admission_id":aid,
                            "admission_sha256":state["admission_sha256"],"binding":b,"consumed_at":state["consumed_at"],
                            "execution_status":"NOT_EXECUTED","production_authorized":False,
                            "operational_decision":"DENY","executed_on_host":False}
            except (ValueError,KeyError,TypeError,sqlite3.Error):
                return self.respond(409,{"detail":"unverified owner readback"})
            return self.respond(200,result)
        def read_body(self):
            lengths=self.headers.get_all("Content-Length",[])
            require(len(lengths)==1 and lengths[0].isascii() and lengths[0].isdecimal()
                    and 0<int(lengths[0])<=4096 and not self.headers.get("Transfer-Encoding"),"invalid request framing")
            self.connection.settimeout(3)
            raw=self.rfile.read(int(lengths[0]))
            def pairs(items):
                out={}
                for k,v in items:
                    require(k not in out,"duplicate request key")
                    out[k]=v
                return out
            require(len(raw)==int(lengths[0]),"incomplete request")
            return json.loads(raw,object_pairs_hook=pairs)
        def do_POST(self):
            if cache_mode:
                if not self.allowed(action_token):
                    return self.respond(401,{"detail":"unauthorized"})
                if self.path!="/internal/e32-cache/restore":
                    return self.respond(404,{"detail":"unsupported"})
                try:
                    require(enabled() is True,"owner disabled")
                    return self.respond(200,cache_owner.restore(self.read_body()))
                except (ValueError,KeyError,TypeError,OSError,sqlite3.Error,HTTPException):
                    return self.respond(409,{"detail":"unverified cache action"})
            if read_only:return self.respond(405,{"detail":"read-only"})
            if not self.allowed(action_token):
                return self.respond(401,{"detail":"unauthorized"})
            if self.path!="/internal/dependency/restore":
                return self.respond(404,{"detail":"unsupported"})
            try:
                body=self.read_body()
                require(type(body) is dict and body.pop("workflow_id",None)==journal._run_id,"foreign workflow")
                validate_dependency_args(body)
                require(enabled() is True,"owner disabled")
                result=journal.execute_fixture_once(body,execution_enabled=enabled)
            except (ValueError,KeyError,TypeError,OSError,sqlite3.Error):
                return self.respond(409,{"detail":"unverified owner action"})
            return self.respond(200,result)
    # Deployment must hand over exclusive use of thread-compatible guard DBs.
    # One server thread serializes all journal and guard operations. Do not
    # access those connections from the calling thread until shutdown.
    address=("127.0.0.1",0)
    if internal_lab is True:
        require(os.environ.get("E32_OWNER_INTERNAL_LAB")=="1","internal LAB not enabled")
        ip=ipaddress.ip_address(socket.gethostbyname("dependency-target"))
        require(ip.version==4 and ip.is_private and not ip.is_loopback and not ip.is_link_local
                and str(ip)==socket.gethostbyname(socket.gethostname()),"owner network identity mismatch")
        address=(str(ip),818)
    with HTTPServer(address,Handler) as server:
        thread=threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        try:yield server.server_address[1]
        finally:
            server.shutdown()
            thread.join(timeout=3)
