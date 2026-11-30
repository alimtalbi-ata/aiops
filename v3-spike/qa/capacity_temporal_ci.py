"""CI-only actual product Temporal/Worker/Policy and owned target campaign.
Plan remains a contract fixture, never a model-generated autonomous admission.
No direct host ports or arbitrary relay destinations.
"""
import asyncio,contextlib,hmac,http.client,json,os,re,sys,threading
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from temporalio.api.enums.v1 import EventType
from temporalio.client import Client
from worker.v3_e17_activity import read_json
from worker.v3_autonomous_contract import CAPACITY_WORKFLOW,CAPACITY_ACTIVITY,validate_capacity_result
from capacity_target_owner import CapacityOwner,serve_capacity
from enterprise_context import digest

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
            if host=="core":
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

def policy_readback(ident):
    return read_json("policy",813,"GET","/internal/capacity/admissions/"+ident,os.environ["V3_CAPACITY_READBACK_TOKEN"])

async def collect(rid,args):
    client=await asyncio.wait_for(Client.connect("temporal:7233"),timeout=5)
    handle=client.get_workflow_handle(rid)
    receipt=await asyncio.wait_for(handle.result(),timeout=50)
    history=await asyncio.wait_for(handle.fetch_history(),timeout=5)
    starts=[e.workflow_execution_started_event_attributes for e in history.events if e.event_type==EventType.EVENT_TYPE_WORKFLOW_EXECUTION_STARTED]
    scheduled=[e.activity_task_scheduled_event_attributes for e in history.events if e.event_type==EventType.EVENT_TYPE_ACTIVITY_TASK_SCHEDULED]
    started=[e.activity_task_started_event_attributes for e in history.events if e.event_type==EventType.EVENT_TYPE_ACTIVITY_TASK_STARTED]
    completed=[e.activity_task_completed_event_attributes for e in history.events if e.event_type==EventType.EVENT_TYPE_ACTIVITY_TASK_COMPLETED]
    terminal=[e.workflow_execution_completed_event_attributes for e in history.events if e.event_type==EventType.EVENT_TYPE_WORKFLOW_EXECUTION_COMPLETED]
    assert history.workflow_id==rid and len(starts)==len(scheduled)==len(started)==len(completed)==len(terminal)==1
    assert starts[0].workflow_type.name==CAPACITY_WORKFLOW and scheduled[0].activity_type.name==CAPACITY_ACTIVITY
    assert scheduled[0].retry_policy.maximum_attempts==started[0].attempt==1
    assert await client.data_converter.decode(starts[0].input.payloads)==[args]
    assert await client.data_converter.decode(scheduled[0].input.payloads)==[args]
    assert await client.data_converter.decode(completed[0].result.payloads)==[receipt]
    assert await client.data_converter.decode(terminal[0].result.payloads)==[receipt]
    return receipt,{"workflow_id":rid,"workflow_type":CAPACITY_WORKFLOW,"activity_type":CAPACITY_ACTIVITY,
        "attempt":1,"history_events":len(history.events),"receipt_sha256":digest(receipt)}

def run_action(target,a,read_run,root,*,load_verified=None):
    p=a["plan"];rid=p["run_id"];review=p["review_id"]
    owner=CapacityOwner(target=target,review_id=review,run_id=rid,context_sha256=p["target_context_sha256"],
        load_verified=load_verified if load_verified is not None else lambda _:a,read_run=read_run,receipt_root=root)
    with serve_capacity(owner):
        grant=read_json("policy",813,"POST","/internal/capacity/issue",os.environ["V3_CAPACITY_ISSUER_TOKEN"],{"review_id":review})
        args={**grant,"review_id":review,"plan_sha256":a["plan_sha256"]}
        submitted=read_json("worker",815,"POST","/api/v3/lab/capacity/autonomous-start/"+rid,TOKEN,args)
        assert submitted["workflow_id"]==rid and submitted["executor"]=="temporal" and submitted["production_authorized"] is False
        receipt,proof=asyncio.run(collect(rid,args))
        validate_capacity_result(receipt,read_run(),args,policy_readback(args["admission_id"]))
        assert json.loads((root/(receipt["receipt_id"]+".json")).read_text())==receipt
        return receipt,proof

def prove_policy_denial(target,a,read_run,root,*,load_verified):
    """Actual authenticated product refusal, not just local evaluation.

    Require successful context delivery of the exact negative proposal:
    a disconnected owner or malformed response cannot count as this test.
    """
    p=a["plan"];review=p["review_id"];rid=p["run_id"];served=[]
    assert p["state"]=="ESCALATE" and p["lab_action"] is None
    class ObservedOwner(CapacityOwner):
        def input(self,ident):
            result=super().input(ident)
            served.append(digest(result))
            return result
    owner=ObservedOwner(target=target,review_id=review,run_id=rid,context_sha256=p["target_context_sha256"],
        load_verified=load_verified,read_run=read_run,receipt_root=root)
    before=sorted(p.name for p in root.glob("ACT-*.json"))
    with serve_capacity(owner):
        conn=http.client.HTTPConnection("policy",813,timeout=10)
        try:
            conn.request("POST","/internal/capacity/issue",body=json.dumps({"review_id":review}),
                headers={"Authorization":"Bearer "+os.environ["V3_CAPACITY_ISSUER_TOKEN"],"Content-Type":"application/json"})
            res=conn.getresponse();raw=res.read(4097)
            assert len(raw)<=4096
            body=json.loads(raw)
            assert res.status==409 and body=={"operational_decision":"DENY","production_authorized":False}
        finally:conn.close()
    assert served==[digest(a)]
    assert target.attempts==0 and before==sorted(p.name for p in root.glob("ACT-*.json"))
    return {"http_status":409,"response":body,"verified_context_sha256":served[0],"admission_granted":False,
        "action_receipts_unchanged":True,"production_authorized":False}


def main():
    assert os.environ["GITHUB_ACTIONS"]=="true" and os.environ["RUNNER_ENVIRONMENT"]=="github-hosted"
    from multidomain_capacity_action_verify import main as campaign
    real_ai=os.environ.get("CAPACITY_REAL_AI")=="1"
    if len(sys.argv)==2 and sys.argv[1]=="readback":
        assert real_ai
        with relays():report=campaign("readback","/proof/capacity-real-ai.json",orchestrated=True,real_ai=True)
        print(json.dumps(report,sort_keys=True));return
    assert len(sys.argv)==1
    if real_ai:
        PORTS.update({18114:("v3-capacity-ai-a",11434,{"GET":r"/api/(?:tags|version)","POST":r"/v1/chat/completions"}),
                      18115:("v3-capacity-ai-c",11434,{"GET":r"/api/(?:tags|version)","POST":r"/v1/chat/completions"})})
    report_path=None if real_ai else "/proof/capacity-persisted.json"
    if real_ai and os.path.exists("/proof/capacity-persisted.json"):
        raise ValueError("unexpected archive mounted in real-model campaign")
    with relays():report=campaign("publish",report_path,orchestrated=True,real_ai=real_ai)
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
