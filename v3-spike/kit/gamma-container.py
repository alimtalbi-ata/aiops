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
    18110:("core",810,{"GET":r"/api/noc/(?:incident-catalog|runs/(?:RUN-CI-CONTEXT|RUN-[A-F0-9]{16})(?:/e17-receipt)?)","POST":r"/api/(?:incidents|runs|runs/RUN-[A-F0-9]{16}/gates)"}),
    18111:("twin",811,{"GET":r"/api/twin/(?:graph|impact/NODE-CI-[A-Z0-9-]{1,80})"}),
    18112:("evidence",812,{"GET":r"/api/evidence\?run_id=(?:RUN-CI-CONTEXT|RUN-[A-F0-9]{16})&limit=20","POST":r"/api/evidence"}),
    18113:("policy",813,{"POST":r"/api/policy/check"}),
}
E36_EVIDENCE_ROUTE = re.compile(
    r"/internal/evidence/e36/"
    r"RUN-[A-F0-9]{16}/EVD-[A-F0-9]{16}"
    r"\?offset=(0|[1-9][0-9]{0,7})"
    r"&limit=([1-9][0-9]{0,4})"
)


def e36_evidence_allowed(host, method, path, history_only):
    if (
        host != "evidence"
        or method != "GET"
        or history_only
        or os.getenv("AIOPS_V3_GAMMA_CONTAINER_LAB") != "1"
        or os.getenv("AIOPS_V3_GAMMA_E36_LAB") != "1"
        or os.getenv("AIOPS_V3_E36_EVIDENCE_READBACK") != "1"
    ):
        return False

    match = E36_EVIDENCE_ROUTE.fullmatch(path)

    if match is None:
        return False

    offset, limit = map(int, match.groups())

    return (
        0 <= offset <= 10485760
        and 1 <= limit <= 16384
    )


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
            history_only=getattr(self.server,"history_only",False)
            if history_only and method!="GET":
                raise ValueError("historical relay is read only")
            allowed=routes.get(method,r"(?!)")
            if history_only and host=="core":
                allowed=r"/api/noc/(?:incident-catalog|runs/RUN-[A-F0-9]{16}(?:\?include_ingestion_scenario=true)?)"
            e36_route = e36_evidence_allowed(
                host, method, self.path, history_only
            )

            if not e36_route and not re.fullmatch(allowed,self.path):
                raise ValueError("unsupported route")
            stage="authentication"
            headers={"Accept":"application/json","Content-Type":"application/json"}
            if host=="core" or e36_route:
                auth=self.headers.get("Authorization","")
                if not hmac.compare_digest(auth,"Bearer "+TOKEN): raise ValueError("internal token required")
                headers["Authorization"]=auth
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
                if e36_route and response.status == 200:
                    self.send_response(200)
                    self.send_header("Content-Type","application/json")
                    self.send_header("Cache-Control","no-store")
                    self.send_header("Content-Length",str(len(raw)))
                    self.end_headers()
                    self.wfile.write(raw)
                else:
                    self.reply(response.status,raw)
            finally: conn.close()
        except Exception as exc:
            print("GAMMA_RELAY_FAILURE",service,method,stage,type(exc).__name__,flush=True)
            self.reply(503,b'{"policy":"DENY"}')

@contextmanager
def relay(port, *, history_only=False):
    with ThreadingHTTPServer(("127.0.0.1",port),Relay) as http:
        http.history_only=history_only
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
    history=os.getenv("AIOPS_V3_GAMMA_HISTORY_LAB","0")
    if history not in ("0","1"):
        raise SystemExit("invalid GAMMA LAB profile")
    dgx=os.getenv("AIOPS_V3_GAMMA_DGX_LAB","0")
    if dgx not in ("0","1") or (dgx=="1" and history=="1"):
        raise SystemExit("invalid DGX synthetic LAB profile")
    if history=="1":
        if os.getenv("AIOPS_V3_GAMMA_E32_ARCHIVE_LAB","0")!="0":
            raise SystemExit("separate historical profiles required")
        from enterprise_proxy_gamma_history import deployment_catalog
        state=Path("/state/enterprise-proxy")
        info=state.lstat()
        sha=os.environ.get("V3_GAMMA_HISTORY_SOURCE_SHA","")
        if (state.resolve()!=state or not stat.S_ISDIR(info.st_mode)
                or info.st_uid!=os.getuid() or info.st_mode&0o077
                or not re.fullmatch(r"[a-f0-9]{40}",sha)
                or any(k in os.environ for k in ("V3_ENTERPRISE_PROXY_ACTIVITY_TOKEN",
                    "V3_ENTERPRISE_PROXY_READBACK_TOKEN","ENTERPRISE_PROXY_OWNER_INTERNAL_LAB"))):
            raise SystemExit("explicit existing private historical LAB required")
        with ExitStack() as stack:
            for port in (18110,18111,18112):
                stack.enter_context(relay(port,history_only=True))
            catalog=deployment_catalog(state,source_sha=sha,token=TOKEN)
            with server(port=18080,core_config=(18110,TOKEN,"RUN-CI-CONTEXT"),
                        context_config=(18111,18112,"NODE-CI-ROOT","INC-CI-CONTEXT"),
                        enterprise_clock=EnterpriseClock.open_historical(state),
                        enterprise_proxy_history=catalog,historical_container_lab=True) as gamma_http:
                gamma_http.serve_forever()
        sys.exit(0)
    from e32_archive_portal import deployment_page
    archive_page=deployment_page()
    enterprise_status=os.getenv("AIOPS_V3_GAMMA_ENTERPRISE_STATUS","0")
    if enterprise_status not in ("0","1"):
        raise SystemExit("invalid Enterprise status profile")
    providers=None
    fallback=os.getenv("AIOPS_V3_GAMMA_DGX_FALLBACK_LAB","0")
    if fallback not in ("0","1"):
        raise SystemExit("invalid DGX fallback profile")
    if dgx!=fallback:
        raise SystemExit("explicit paired DGX fallback profile required")
    if dgx=="1":
        from dgx_fallback_router import lab_pair
        analyst,critic=lab_pair()
        providers={"analyst":analyst,"critic":critic}
    with ExitStack() as stack:
        for port in PORTS: stack.enter_context(relay(port))
        with server(port=18080,core_config=(18110,TOKEN,"RUN-CI-CONTEXT"),
                    context_config=(18111,18112,"NODE-CI-ROOT","INC-CI-CONTEXT"),
                    policy_port=18113,enterprise_clock=EnterpriseClock(root),container_lab=True,e32_archive_html=archive_page,
                    enterprise_status_enabled=enterprise_status=="1",ai_providers=providers) as gamma_http:
            gamma_http.serve_forever()
