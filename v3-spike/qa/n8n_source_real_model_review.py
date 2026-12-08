"""Source-only real model review, canonical gateway/Core, no action or product qualification."""
import importlib.util,json,os,re,sys
from pathlib import Path
from contextlib import contextmanager,ExitStack
import select,socket,socketserver,threading
from n8n_measured_handoff import review_only,read_admission
from lab_enterprise_component_proxies import digest,require
from worker.v3_e17_activity import read_json

@contextmanager
def local_relays(real_models=False):
    # Fixed internal destinations only; no listening on container interface.
    with ExitStack() as stack:
        endpoints=(("core",18110,810),)
        if real_models:
            endpoints+=(("v3-enterprise-a",18114,11434),("v3-enterprise-c",18115,11434))
        # Model calls may be silent during CPU inference; owner and HTTP client
        # still enforce the original freshness and request deadlines.
        for host,local,remote in endpoints:
            def handler(destination,port,idle_timeout):
                class Relay(socketserver.BaseRequestHandler):
                    def handle(self):
                        with socket.create_connection((destination,port),timeout=5) as upstream:
                            self.request.settimeout(5)
                            upstream.settimeout(5)
                            while True:
                                readable,_,_=select.select([self.request,upstream],[],[],idle_timeout)
                                if not readable:return
                                for source in readable:
                                    raw=source.recv(65536)
                                    if not raw:return
                                    (upstream if source is self.request else self.request).sendall(raw)
                return Relay
            server=stack.enter_context(socketserver.ThreadingTCPServer(("127.0.0.1",local),handler(host,remote,55 if host in ("v3-enterprise-a","v3-enterprise-c") else 8)))
            server.daemon_threads=True
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            stack.callback(server.shutdown)
        yield

def main():
    require(os.getenv("GITHUB_ACTIONS")=="true" and os.getenv("RUNNER_ENVIRONMENT")=="github-hosted"
            and os.getenv("AIOPS_N8N_REAL_MODEL_LAB")=="1" and os.getuid()!=0,"disposable CI only")
    sha=os.environ["V3_CLIENT_SOURCE_SHA"];token=os.environ["V3_LAB_TOKEN"]
    require(re.fullmatch(r"[a-f0-9]{40}",sha) and re.fullmatch(r"[a-f0-9]{64}",token),"CI identity")
    spec=importlib.util.spec_from_file_location("n8n_gateway","/src/integration/n8n/v3/gateway.py")
    gateway=importlib.util.module_from_spec(spec);spec.loader.exec_module(gateway)
    model_names=("qwen2.5:0.5b-instruct","qwen2.5:7b-instruct")
    providers=tuple({"endpoint":f"http://127.0.0.1:{port}/v1/chat/completions","model":model}
                    for port,model in zip((18114,18115),model_names))
    report={"classification":"SOURCE_N8N_REAL_MODEL_REVIEW_ONLY","source_sha":sha,"result":"INCOMPLETE",
            "source_lab":True,"installed_distribution_qualified":False,"n8n_cli_executed":False,
            "production_authorized":False,"action_authorized":False,"worker_executions":0}
    def save():
        print(json.dumps(report,sort_keys=True),flush=True)
    try:
        # Reuse actual gateway admission logic with fixed Core transport.
        raw=json.dumps({"event_id":"REALAI1","family":"VCENTER_API_DOWN","synthetic":True,"tenant":"synthetic-demo"}).encode()
        receipt=gateway.admit(raw,lambda *args:gateway.core_call(token,*args))
        rid=receipt["run_id"];report["gateway_receipt"]=receipt
        with local_relays(real_models=True):
            admission=read_admission(18110,token,rid)
            report["canonical_admission"]=admission
            review=review_only(18110,token,rid,*providers)
            report["review"]=review
            require(read_admission(18110,token,rid)==admission,"canonical state changed")
        v=review["review_bundle"]["review"]
        calls=v["invocations"]
        require(review["receipt_sha256"]==digest({k:x for k,x in review.items() if k!="receipt_sha256"}),"review hash")
        require(review["run_id"]==rid and review["incident_id"]==receipt["incident_id"]
                and review["core_admission_sha256"]==digest(admission),"canonical binding")
        require(all(c["model"]==model_names[i] and c["prompt_version"]=="E33_V2" and c["retry_count"]==0
                    for i,c in enumerate(calls)),"model receipt mismatch")
        require(all(review[k] is False for k in ("persisted_evidence","durable_review_persisted","live_freshness_attested",
                                                 "execution_submitted","production_authorized","action_authorized")),"unexpected authority")
        # Abstention is a valid result, but not proof that both models ran.
        report["result"]="PASS_REAL_MODEL_PAIR" if len(calls)==2 and all(c["status"]=="VALIDATED" for c in calls) else "INCOMPLETE_MODEL_PAIR"
        save()
        require(report["result"]=="PASS_REAL_MODEL_PAIR","two validated model calls required")
    except Exception as exc:
        if report["result"]=="INCOMPLETE":
            report["result"]="FAIL"
            report["error_type"]=type(exc).__name__;save()
        raise SystemExit(1) from None

if __name__=="__main__":main()
