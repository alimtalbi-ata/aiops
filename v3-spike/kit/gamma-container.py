"""Container-only synthetic GAMMA with embedded HITL; no Docker socket."""
from contextlib import ExitStack,contextmanager
import hmac
import json
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import os
from pathlib import Path
import re
import stat
import sys
import threading

sys.path.insert(0,"/lab/vertical")
from enterprise_clock import EnterpriseClock
from http_demo import server

TOKEN=os.environ["AIOPS_INTERNAL_TOKEN"]
PORTS={
    18110:("core",810,{"GET":r"/api/noc/(?:incident-catalog|runs/(?:RUN-CI-CONTEXT|RUN-[A-F0-9]{16})(?:/e17-receipt|\?include_ingestion_scenario=true)?)","POST":r"/api/(?:incidents|runs|runs/RUN-[A-F0-9]{16}/gates)"}),
    18111:("twin",811,{"GET":r"/api/twin/(?:graph|impact/NODE-CI-[A-Z0-9-]{1,80})"}),
    18112:("evidence",812,{"GET":r"/api/evidence\?run_id=(?:RUN-CI-CONTEXT|RUN-[A-F0-9]{16})&limit=20","POST":r"/api/evidence"}),
    18113:("policy",813,{"POST":r"/api/policy/check"}),
}
class Relay(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def reply(self,status,data):
        self.send_response(status)
        self.send_header("Content-Type","application/json")
        self.send_header("Content-Length",str(len(data)))
        self.end_headers()
        self.wfile.write(data)
    def do_GET(self): self.forward("GET")
    def do_POST(self): self.forward("POST")
    def forward(self,method):
        stage="route"
        service="unknown"
        try:
            host,port,routes=PORTS[self.server.server_port]
            service=host
            if not re.fullmatch(routes.get(method,r"(?!)"),self.path): raise ValueError("unsupported route")
            stage="authentication"
            headers={"Accept":"application/json","Content-Type":"application/json"}
            if host=="core":
                auth=self.headers.get("Authorization","")
                if not hmac.compare_digest(auth,"Bearer "+TOKEN): raise ValueError("internal token required")
                headers["Authorization"]=auth
            elif host=="evidence":
                # Evidence is an internal dependency of the trusted GAMMA relay.
                # Never forward a caller-supplied credential or expose the token.
                headers["Authorization"]="Bearer "+TOKEN
            stage="body"
            body=None
            if method=="POST":
                n=int(self.headers.get("Content-Length","0"))
                if not 0<n<=65536: raise ValueError("bounded body required")
                body=self.rfile.read(n)
                if host=="core" and self.path.endswith("/gates"):
                    stage="policy_scope"
                    value=json.loads(body)
                    if (type(value) is not dict or set(value)!={"stage","evidence_ids"} or value["stage"]!="POLICY"
                            or type(value["evidence_ids"]) is not list or not 1<=len(value["evidence_ids"])<=20
                            or not all(isinstance(e,str) and re.fullmatch(r"EVD-[A-F0-9]{16}",e) for e in value["evidence_ids"])
                            or len(set(value["evidence_ids"]))!=len(value["evidence_ids"])):
                        raise ValueError("bounded ingestion policy required")
            stage="upstream"
            conn=HTTPConnection(host,port,timeout=5)
            try:
                conn.request(method,self.path,body=body,headers=headers)
                response=conn.getresponse()
                raw=response.read(65537)
                if len(raw)>65536 or 300<=response.status<400: raise ValueError("invalid upstream")
                print("GAMMA_RELAY",service,method,"status",response.status,flush=True)
                self.reply(response.status,raw)
            finally: conn.close()
        except Exception as exc:
            print("GAMMA_RELAY_FAILURE",service,method,stage,type(exc).__name__,flush=True)
            self.reply(503,b'{"policy":"DENY"}')

@contextmanager
def relay(port):
    with ThreadingHTTPServer(("127.0.0.1",port),Relay) as http:
        t=threading.Thread(target=http.serve_forever)
        t.start()
        try: yield
        finally:
            http.shutdown()
            t.join(5)

if __name__=="__main__":
    root=Path("/audit")
    info=root.lstat()
    if (os.getenv("AIOPS_V3_GAMMA_CONTAINER_LAB")!="1" or os.getuid()!=1000
        or not re.fullmatch(r"[a-f0-9]{64}",TOKEN) or root.resolve()!=root
        or not stat.S_ISDIR(info.st_mode) or info.st_uid!=os.getuid() or info.st_mode&0o077):
        raise SystemExit("private nonroot synthetic GAMMA profile required")
    from e34_oci_live_evidence import read_live
    with ExitStack() as stack:
        for port in PORTS: stack.enter_context(relay(port))
        with server(port=18080,core_config=(18110,TOKEN,"RUN-CI-CONTEXT"),
                    context_config=(18111,18112,"NODE-CI-ROOT","INC-CI-CONTEXT"),
                    policy_port=18113,enterprise_clock=EnterpriseClock(root),container_lab=True,
                    e34_oci_readback=lambda run_id: read_live(run_id,TOKEN)) as gamma_http:
            gamma_http.serve_forever()
