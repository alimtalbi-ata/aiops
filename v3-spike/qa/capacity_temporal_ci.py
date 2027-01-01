"""CI-only actual product Temporal/Worker/Policy and owned target campaign.
Plan remains a contract fixture, never a model-generated autonomous admission.
No direct host ports or arbitrary relay destinations.
"""
import asyncio,contextlib,hmac,http.client,json,os,re,sys,threading
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path

TOKEN=os.environ["AIOPS_INTERNAL_TOKEN"]
PORTS={
    18110:("core",810,{"GET":r"/api/(?:noc/runs/RUN-[A-F0-9]{16}|runs/RUN-[A-F0-9]{16})","POST":r"/api/(?:incidents|runs|runs/RUN-[A-F0-9]{16}/gates)"}),
    18111:("twin",811,{"GET":r"/api/twin/(?:graph|impact/NODE-CI-[A-Z0-9-]{1,80})"}),
    18112:("evidence",812,{"GET":r"/api/evidence\?run_id=RUN-[A-F0-9]{16}&limit=20","POST":r"/api/evidence"}),
}

class Relay(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def reply(self,status,raw):
        self.send_response(status);self.send_header("Content-Type","application/json")
        self.send_header("Content-Length",str(len(raw)));self.end_headers();self.wfile.write(raw)
    def do_GET(self):self.forward("GET")
    def do_POST(self):self.forward("POST")
    def forward(self,method):
        try:
            host,port,routes=PORTS[self.server.server_port]
            if not re.fullmatch(routes.get(method,r"(?!)"),self.path):raise ValueError("route")
            headers={"Accept":"application/json","Content-Type":"application/json"}
            if host in ("core","evidence"):
                # Evidence is an authenticated internal data service too.
                if not hmac.compare_digest(self.headers.get("Authorization",""),"Bearer "+TOKEN):raise ValueError("auth")
                headers["Authorization"]="Bearer "+TOKEN
            raw=None
            if method=="POST":
                n=int(self.headers.get("Content-Length","0"))
                if not 0<n<=65536:raise ValueError("body")
                raw=self.rfile.read(n)
                if self.path.endswith("/gates"):
                    body=json.loads(raw)
                    if set(body)!={"stage","evidence_ids"} or body["stage"]!="POLICY":raise ValueError("gate")
            model=host in ("v3-capacity-ai-a","v3-capacity-ai-c")
            if model and method=="POST":
                body=json.loads(raw)
                expected="qwen2.5:0.5b-instruct" if host.endswith("-a") else "qwen2.5:7b-instruct"
                if body.get("model")!=expected or body.get("stream",False) is not False:raise ValueError("model scope")
            conn=http.client.HTTPConnection(host,port,timeout=125 if model else 5)
            try:
                conn.request(method,self.path,body=raw,headers=headers)
                res=conn.getresponse();data=res.read(65537)
                if len(data)>65536 or 300<=res.status<400:raise ValueError("response")
                self.reply(res.status,data)
            finally:conn.close()
        except Exception:self.reply(503,b'{"policy":"DENY"}')

@contextlib.contextmanager
def relays():
    with contextlib.ExitStack() as stack:
        threads=[]
        for port in PORTS:
            server=stack.enter_context(ThreadingHTTPServer(("127.0.0.1",port),Relay))
            thread=threading.Thread(target=server.serve_forever)
            thread.start();threads.append((server,thread))
        try:yield
        finally:
            for server,thread in threads:server.shutdown();thread.join(5)

# The CI wrapper preserves the existing fixture-only fallback. The product
# transport requires explicit owned proposal and credential readers.
from capacity_product_transport import collect
from capacity_product_transport import (run_action as product_action,
    policy_readback as product_readback,prove_policy_denial as product_denial)

def policy_readback(ident):
    return product_readback(ident,env=os.environ)

def run_action(target,a,read_run,root,*,load_verified=None):
    return product_action(target,a,read_run,root,
        load_verified=load_verified if load_verified is not None else lambda _:a,env=os.environ)

def run_actions(items,root):
    from capacity_product_transport import run_actions as product_batch
    return product_batch(items,root,env=os.environ)

def prove_policy_denial(target,a,read_run,root,*,load_verified):
    return product_denial(target,a,read_run,root,load_verified=load_verified,env=os.environ)

def main():
    assert os.environ["GITHUB_ACTIONS"]=="true" and os.environ["RUNNER_ENVIRONMENT"]=="github-hosted"
    from multidomain_capacity_action_verify import main as campaign
    real_ai=os.environ.get("CAPACITY_REAL_AI")=="1"
    if len(sys.argv)==2 and sys.argv[1]=="readback":
        assert real_ai
        with relays():report=campaign("readback","/proof/capacity-real-ai.json",orchestrated=True,real_ai=True)
        print(json.dumps(report,sort_keys=True));return
    if sys.argv[1:] not in ([],["ready"]) or (sys.argv[1:]==["ready"] and not real_ai):
        raise ValueError("invalid bounded campaign command")
    dispatch_strategy="ready" if sys.argv[1:]==["ready"] else "batch"
    if real_ai:
        PORTS.update({18114:("v3-capacity-ai-a",11434,{"GET":r"/api/(?:tags|version)","POST":r"/v1/chat/completions"}),
                      18115:("v3-capacity-ai-c",11434,{"GET":r"/api/(?:tags|version)","POST":r"/v1/chat/completions"})})
    report_path=None if real_ai else "/proof/capacity-persisted.json"
    if real_ai and os.path.exists("/proof/capacity-persisted.json"):
        raise ValueError("unexpected archive mounted in real-model campaign")
    with relays():report=campaign("publish",report_path,orchestrated=True,real_ai=real_ai,dispatch_strategy=dispatch_strategy)
    assert report["worker"]=="TEMPORAL" and len(report["cases"])==3
    for case in report["cases"]:
        if case.get("status")=="ESCALATED":
            assert real_ai and case["worker_submissions"]==0 and case["action_attempts"]==0
        else:
            assert case["temporal"]["attempt"]==1 and case["temporal"]["receipt_sha256"]==case["receipt_sha256"]
    print(json.dumps(report,sort_keys=True))

if __name__=="__main__":
    # When run as a script, campaign imports this same module; alias avoids
    # constructing another independent module instance.
    sys.modules["capacity_temporal_ci"]=sys.modules[__name__]
    main()
