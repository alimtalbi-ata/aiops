"""Fixed private S3 owner bridge for one LAB admission; never a public endpoint.
Production Worker has no Docker socket. Hosted runner owns physical mutation.
"""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler,HTTPServer
import hmac
import ipaddress
import json
import os
import re
import threading
from novashop_s3_admission import NovaShopAdmissionJournal,require
from novashop_s3_effect import execute_once,read_effect
from worker.v3_novashop_transport import validate_args

@contextmanager
def owner_server(journal,admission_id,*,gateway,worker_ip,action_token,read_token,enabled,fixture=False,oci_install=None):
    require(type(journal) is NovaShopAdmissionJournal and callable(enabled)
            and all(type(t) is str and re.fullmatch(r"[a-f0-9]{64}",t) for t in (action_token,read_token))
            and action_token!=read_token and re.fullmatch(r"LAB-[a-f0-9]{32}",admission_id))
    ip,peer=ipaddress.ip_address(gateway),ipaddress.ip_address(worker_ip)
    if fixture:
        require(ip.is_loopback and peer.is_loopback and enabled() is False)
        address=(gateway,0)
    else:
        require(os.getenv("GITHUB_ACTIONS")=="true" and os.getenv("RUNNER_ENVIRONMENT")=="github-hosted"
                and os.getenv("NOVASHOP_S3_EFFECT_LAB")=="1"
                and ip.version==peer.version==4 and ip.is_private and peer.is_private
                and not ip.is_loopback and not peer.is_loopback and not ip.is_link_local
                and not peer.is_link_local and ip!=peer)
        address=(gateway,18190)
    binding=journal.read(admission_id)["record"]["binding"]
    if journal._owner.expected_oci_image is None:
        require(oci_install is None)
    else:
        from novashop_oci_owner import VerifiedOCIInstall
        require(not fixture and type(oci_install) is VerifiedOCIInstall and oci_install.pin==journal._owner.expected_oci_image)
    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            super().setup();self.connection.settimeout(3)
        def log_message(self,*args):pass
        def respond(self,status,result):
            raw=json.dumps(result,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
            self.send_response(status);self.send_header("Content-Type","application/json")
            self.send_header("Content-Length",str(len(raw)));self.send_header("Cache-Control","no-store")
            self.end_headers();self.wfile.write(raw)
        def allowed(self,token):
            headers=self.headers.get_all("Authorization",[])
            return self.client_address[0]==worker_ip and len(headers)==1 and hmac.compare_digest(headers[0],"Bearer "+token)
        def do_GET(self):
            if not self.allowed(read_token):return self.respond(401,{"detail":"unauthorized"})
            m=re.fullmatch(r"/internal/novashop-s3/(plan|consumed|receipt)/(LAB-[a-f0-9]{32})",self.path)
            if not m or m[2]!=admission_id:return self.respond(404,{"detail":"unsupported"})
            try:
                state=journal.read(admission_id)
                require(state["record"]["binding"]==binding)
                if m[1]=="plan":
                    require(enabled() is True and state["consumed_at"] is None
                            and journal._eligible(binding["review_id"])==binding)
                    result=state
                elif m[1]=="consumed":
                    require(state["consumed_at"] is not None);result=state
                else:result=read_effect(journal,admission_id)
            except Exception:
                return self.respond(409,{"detail":"unverified owner readback"})
            return self.respond(200,result)
        def do_POST(self):
            if not self.allowed(action_token):return self.respond(401,{"detail":"unauthorized"})
            if self.path!="/internal/novashop-s3/restore":return self.respond(404,{"detail":"unsupported"})
            try:
                require(enabled() is True and not fixture)
                lengths=self.headers.get_all("Content-Length",[])
                require(len(lengths)==1 and lengths[0].isascii() and lengths[0].isdecimal()
                        and len(lengths[0])<=4 and 0<int(lengths[0])<=4096 and not self.headers.get("Transfer-Encoding"))
                def pairs(items):
                    out={}
                    for k,v in items:require(k not in out);out[k]=v
                    return out
                raw=self.rfile.read(int(lengths[0]));require(len(raw)==int(lengths[0]))
                body=json.loads(raw,object_pairs_hook=pairs)
                require(type(body) is dict and body.pop("workflow_id",None)==binding["workflow_id"]
                        and body.get("admission_id")==admission_id)
                validate_args(body)
                result=execute_once(journal,body,execution_enabled=enabled,oci_install=oci_install)
            except Exception:
                return self.respond(409,{"detail":"unverified owner action"})
            return self.respond(200,result)
    with HTTPServer(address,Handler) as server:
        thread=threading.Thread(target=server.serve_forever,kwargs={"poll_interval":0.05},daemon=True)
        thread.start()
        try:yield server.server_address[1]
        finally:
            # Join in-flight request before operator cleanup can act on the target.
            server.shutdown();thread.join(timeout=5);require(not thread.is_alive())
