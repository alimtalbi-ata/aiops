"""Private enterprise proxy owner HTTP bridge for one deployment-bound LAB episode.

No admission issuance endpoint, arbitrary host, command, target selection,
automatic retry or Learn. The read and action credentials are distinct.
The journal and owner remain local, not an independent Policy service.
"""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler,HTTPServer
import hmac
import ipaddress
import os
import socket
import json
import re
import sqlite3
import threading
from enterprise_proxy_admission_journal import EnterpriseProxyAdmissionJournal
from lab_enterprise_component_proxies import digest,require
from worker.v3_enterprise_proxy_transport import validate_enterprise_proxy_args

@contextmanager
def enterprise_proxy_owner_server(journal,*,action_token,read_token,enabled,internal_lab=False):
    require(type(journal) is EnterpriseProxyAdmissionJournal and callable(enabled)
            and all(type(t) is str and re.fullmatch(r"[a-f0-9]{64}",t) for t in (action_token,read_token))
            and action_token!=read_token,"invalid private owner configuration")
    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            super().setup()
            self.connection.settimeout(3)
        def log_message(self,*args):pass
        def respond(self,status,result):
            raw=json.dumps(result,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
            self.send_response(status)
            self.send_header("Content-Type","application/json")
            self.send_header("Content-Length",str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
        def allowed(self,token):
            headers=self.headers.get_all("Authorization",[])
            return len(headers)==1 and hmac.compare_digest(headers[0],"Bearer "+token)
        def do_GET(self):
            if not self.allowed(read_token):
                return self.respond(401,{"detail":"unauthorized"})
            match=re.fullmatch(r"/internal/enterprise-proxy/(plan|consumed|receipt)/(LAB-[a-f0-9]{32})",self.path)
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
        def do_POST(self):
            if not self.allowed(action_token):
                return self.respond(401,{"detail":"unauthorized"})
            if self.path!="/internal/enterprise-proxy/restore":
                return self.respond(404,{"detail":"unsupported"})
            try:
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
                body=json.loads(raw,object_pairs_hook=pairs)
                require(type(body) is dict and body.pop("workflow_id",None)==journal._run_id,"foreign workflow")
                validate_enterprise_proxy_args(body)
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
        require(os.environ.get("ENTERPRISE_PROXY_OWNER_INTERNAL_LAB")=="1","internal LAB not enabled")
        ip=ipaddress.ip_address(socket.gethostbyname("enterprise-proxy-target"))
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
