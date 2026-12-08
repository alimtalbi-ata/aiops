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
from http_demo import server, ContainerLabHandler

TOKEN=os.environ["AIOPS_INTERNAL_TOKEN"]
PORTS={
    18110:("core",810,{"GET":r"/api/noc/(?:incident-catalog|runs/(?:RUN-CI-CONTEXT|RUN-[A-F0-9]{16})(?:/e17-receipt)?|runs/RUN-[A-F0-9]{16}/n8n-admission)","POST":r"/api/(?:incidents|runs|runs/RUN-[A-F0-9]{16}/gates)"}),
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
            history_only=getattr(self.server,"history_only",False)
            if history_only and method!="GET":
                raise ValueError("historical relay is read only")
            allowed=routes.get(method,r"(?!)")
            if history_only and host=="core":
                allowed=r"/api/noc/(?:incident-catalog|runs/RUN-[A-F0-9]{16}(?:\?include_ingestion_scenario=true)?)"
            n8n_run=getattr(self.server,"n8n_run",None)
            if n8n_run is not None:
                exact={"core":"/api/noc/runs/"+n8n_run+"/n8n-admission",
                       "twin":"/api/twin/graph",
                       "evidence":"/api/evidence?run_id="+n8n_run+"&limit=20"}
                if method!="GET" or exact.get(host)!=self.path:
                    raise ValueError("n8n historical relay is read only and Run scoped")
                allowed=re.escape(exact[host])
            if not re.fullmatch(allowed,self.path): raise ValueError("unsupported route")
            stage="authentication"
            headers={"Accept":"application/json","Content-Type":"application/json"}
            if host=="core":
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
                self.reply(response.status,raw)
            finally: conn.close()
        except Exception as exc:
            print("GAMMA_RELAY_FAILURE",service,method,stage,type(exc).__name__,flush=True)
            self.reply(503,b'{"policy":"DENY"}')

@contextmanager
def relay(port, *, history_only=False, n8n_run=None):
    with ThreadingHTTPServer(("127.0.0.1",port),Relay) as http:
        http.history_only=history_only
        http.n8n_run=n8n_run
        t=threading.Thread(target=http.serve_forever)
        t.start()
        try: yield
        finally:
            http.shutdown()
            t.join(5)

class N8nDossierHandler(ContainerLabHandler):
    """Fixed, Run-scoped historical LAB surface; no mutation endpoints."""
    def do_GET(self):
        if (not self.trusted_origin() or self.path not in
                ("/","/api/v1/n8n-referral?run_id="+self.server.n8n_run)):
            self.reply(403,b'{"policy":"DENY","production_authorized":false}')
            return
        if self.path=="/":
            self.reply(200,self.server.n8n_page,"text/html; charset=utf-8")
            return
        super().do_GET()

    def reply(self,status,data,*args):
        if status==200 and self.path!="/":
            from lab_enterprise_component_proxies import digest
            try:
                if digest(json.loads(data))!=self.server.n8n_dossier_sha256:
                    raise ValueError("retained dossier changed")
            except Exception:
                return super().reply(503,b'{"error":"N8N_REFERRAL_UNVERIFIED","policy":"DENY","production_authorized":false}')
        return super().reply(status,data,*args)

    def do_POST(self):
        self.reply(403,b'{"policy":"DENY","production_authorized":false}')


def private_path(path, *, directory=False):
    info=path.lstat()
    if (path.resolve(strict=True)!=path or info.st_uid!=os.getuid() or info.st_mode&0o077
            or not (stat.S_ISDIR(info.st_mode) if directory else
                    stat.S_ISREG(info.st_mode) and info.st_nlink==1)):
        raise ValueError("existing private n8n state required")
    return path


def serve_n8n_dossier():
    """Deployment supplies the original, quiescent journal and guard stores.
    The guard volume needs SQLite locking; this does not attest independent
    restore domains. No provisioning, inference, Policy write or Worker."""
    from bounded_http_transport import get_json
    from enterprise_context import Graph
    from enterprise_proxy_archive import ROOTS
    from n8n_measured_handoff import read_admission
    from n8n_guarded_evidence import N8nEvidenceReadback
    from n8n_gamma_referral import project
    from n8n_dossier_page import render_page
    from ai_invocation_ledger import InvocationLedger
    from lab_enterprise_component_proxies import digest
    rid=os.environ.get("V3_GAMMA_N8N_RUN_ID","")
    key=os.environ.get("V3_GAMMA_N8N_GUARD_TOKEN","")
    if (not re.fullmatch(r"RUN-[A-F0-9]{16}",rid)
            or not re.fullmatch(r"[a-f0-9]{64}",key)
            or hmac.compare_digest(key,TOKEN)
            or any(k in os.environ for k in ("V3_ENTERPRISE_PROXY_ACTIVITY_TOKEN",
                "V3_ENTERPRISE_PROXY_READBACK_TOKEN","ENTERPRISE_PROXY_OWNER_INTERNAL_LAB"))):
        raise ValueError("explicit separate n8n historical LAB identity required")
    journal=private_path(Path("/state/n8n-journal"),directory=True)
    guard_dir=private_path(Path("/state/n8n-guard"),directory=True)
    if journal.samefile(guard_dir):
        raise ValueError("separate journal and guard stores required")
    authority=private_path(guard_dir/"authority.db")
    witness=private_path(guard_dir/"witness.db")
    if authority.samefile(witness):
        raise ValueError("distinct guard stores required")
    ready_path=private_path(journal/"dossier.ready.json")
    with ready_path.open("rb") as stream:
        raw=stream.read(4097)
    if len(raw)>4096:
        raise ValueError("invalid dossier completion marker")
    ready=json.loads(raw)
    if (type(ready) is not dict or set(ready)!={"classification","source_sha","run_id","dossier_sha256"}
            or ready["classification"]!="V3_N8N_RETAINED_DOSSIER_READY"
            or ready["run_id"]!=rid
            or not re.fullmatch(r"[a-f0-9]{40}",ready["source_sha"])
            or not re.fullmatch(r"[a-f0-9]{64}",ready["dossier_sha256"])):
        raise ValueError("unverified dossier completion marker")
    clock=EnterpriseClock.open_historical(journal)
    if InvocationLedger.n8n_evidence_attempt_state(clock,rid)!="COMPLETED":
        raise ValueError("completed guarded Evidence required")
    with ExitStack() as stack:
        for port in (18110,18111,18112):
            stack.enter_context(relay(port,n8n_run=rid))
        admission=read_admission(18110,TOKEN,rid)
        resource=ROOTS[admission["family"]]
        graph=Graph(get_json(18111,TOKEN,"/api/twin/graph"))
        config=N8nEvidenceReadback(authority,witness,("synthetic-demo",resource,"COLLECTOR-n8n-proxy"),key,0,graph,18112)
        # Reuse the full guarded historical projection at startup; never repair.
        with config.open() as guard:
            dossier=project(clock,18110,TOKEN,rid,guard=guard,evidence_port=18112)
        if (digest(dossier)!=ready["dossier_sha256"] or dossier["run_id"]!=rid or dossier["persisted_evidence_count"]!=4
                or dossier["action_eligible_evidence_count"]!=0
                or dossier["operational_decision"]!="DENY" or dossier["action_authorized"] is not False):
            raise ValueError("unverified n8n dossier")
        with server(port=18080,core_config=(18110,TOKEN,rid),
                    enterprise_clock=clock,container_lab=True,n8n_evidence_readback=config) as gamma_http:
            gamma_http.n8n_page=render_page(rid)
            gamma_http.n8n_run=rid
            gamma_http.n8n_dossier_sha256=ready["dossier_sha256"]
            gamma_http.RequestHandlerClass=N8nDossierHandler
            gamma_http.serve_forever()


if __name__=="__main__":
    root=Path("/audit")
    info=root.lstat()
    if (os.getenv("AIOPS_V3_GAMMA_CONTAINER_LAB")!="1" or os.getuid()!=1000
        or not re.fullmatch(r"[a-f0-9]{64}",TOKEN) or root.resolve()!=root
        or not stat.S_ISDIR(info.st_mode) or info.st_uid!=os.getuid() or info.st_mode&0o077):
        raise SystemExit("private nonroot synthetic GAMMA profile required")
    history=os.getenv("AIOPS_V3_GAMMA_HISTORY_LAB","0")
    n8n_history=os.getenv("AIOPS_V3_GAMMA_N8N_HISTORY_LAB","0")
    if history not in ("0","1") or n8n_history not in ("0","1"):
        raise SystemExit("invalid GAMMA LAB profile")
    if n8n_history=="1":
        if history!="0" or os.getenv("AIOPS_V3_GAMMA_E32_ARCHIVE_LAB","0")!="0":
            raise SystemExit("separate historical profiles required")
        serve_n8n_dossier()
        sys.exit(0)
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
    with ExitStack() as stack:
        for port in PORTS: stack.enter_context(relay(port))
        with server(port=18080,core_config=(18110,TOKEN,"RUN-CI-CONTEXT"),
                    context_config=(18111,18112,"NODE-CI-ROOT","INC-CI-CONTEXT"),
                    policy_port=18113,enterprise_clock=EnterpriseClock(root),container_lab=True,e32_archive_html=archive_page) as gamma_http:
            gamma_http.serve_forever()
