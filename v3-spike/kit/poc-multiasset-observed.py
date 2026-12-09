"""Measure two independent loopback applications; publish distinct synthetic lab incidents."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
import http.client
import json
import re
import statistics
import sys
import threading
import time
import uuid
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler

P="NODE-CI-ENT-"
CONFIGS=(
    ("NODE-CI-ROOT",P+"ASSET-PAR",P+"APP-PAY",P+"GROUP-FIN",P+"USER-FIN-01",0.12),
    (P+"ASSET-LYO",P+"ASSET-LYO",P+"APP-HR",P+"GROUP-HR",P+"USER-HR-01",0.19),
)

def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

def measured_signal_factory():
    """Common E17 signal construction for measured recovery campaigns."""
    resource,asset,application,*_=CONFIGS[0]
    identity=uuid.uuid4().hex
    base=dict(resource=resource,source="measured-recovery-ci",tenant="synthetic-demo",
              synthetic=True,severity="critical")
    scope=dict(asset_id=asset,application_id=application)
    def metric(phase,samples):
        return dict(base,id=identity+"-"+phase,kind="metric",
                    enterprise=dict(scope,occurred_at=now(),measurement={
                        "classification":"MEASURED_SYNTHETIC_LAB",
                        "method":"HTTP_MONOTONIC_MEDIAN_5","samples_ms":samples}),
                    observation=dict(metric="latency_ms",phase=phase,
                                     value=round(statistics.median(samples),3)))
    def event(name,message,kind="event"):
        return dict(base,id=identity+"-"+name,kind=kind,
                    enterprise=dict(scope,occurred_at=now(),message=message))
    return identity,metric,event

class App(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def do_GET(self):
        if self.path!="/health":
            self.send_error(404)
            return
        time.sleep(self.server.delay)
        self.send_response(200)
        self.send_header("Content-Length","2")
        self.end_headers()
        self.server.records.append({"at":now(),"status":200})
        self.wfile.write(b"OK")


class LabRecoveryTarget(HTTPServer):
    """Single disposable E17 target, owner-local only; no action HTTP route.

    The caller must be the trusted lab service with a verified run/evidence
    context and its own DurableApprovalGate. The target owns its incarnation
    and never accepts a caller-created reservation or arbitrary action.
    Results live only for this process lifetime, not a durable Worker receipt.
    """
    def __init__(self):
        super().__init__(("127.0.0.1",0),App)
        if self.server_port in (7770,7777,7790):
            self.server_close()
            raise RuntimeError("protected port")
        self.delay=.01
        self.records=[]
        self._action_lock=threading.Lock()
        self._fence=None
        self._result=None
        self._state="NOMINAL"

    def inject_fault(self):
        with self._action_lock:
            if self._state!="NOMINAL":
                raise ValueError("fault already injected")
            self.delay=CONFIGS[0][-1]
            self._state="DEGRADED"

    def bind(self,gate,incident,run,evidence,*,read_context,policy_port,named_permission_reader=None):
        from lab_target_fence import LabTargetFence
        from hitl_demo import DurableApprovalGate
        if (not isinstance(gate,DurableApprovalGate) or not callable(read_context)
            or type(policy_port) is not int or not 1024<=policy_port<=65535
            or policy_port in (7770,7777,7790)):
            raise ValueError("server-owned durable gate, context reader and lab Policy required")
        if ((gate.require_named is True and not callable(named_permission_reader))
                or (gate.require_named is False and named_permission_reader is not None)):
            raise ValueError("explicit matching named target configuration required")
        with self._action_lock:
            if self._state!="DEGRADED" or self._fence is not None:
                raise ValueError("target cannot be rebound")
            self._check_context(read_context,gate,incident,run,evidence)
            self._fence=LabTargetFence(run_id=run,incident_id=incident,
                    resource=CONFIGS[0][0],context_sha256=gate.binding(incident,run,evidence))
            self._read_context=read_context
            self._policy_port=policy_port
            self._gate=gate
            self._named_permission_reader=named_permission_reader
            self._incident=incident
            self._run=run
            self._evidence=json.loads(json.dumps(evidence))
            return self._fence.scope()

    @staticmethod
    def _check_context(read_context,gate,incident,run,evidence):
        core,details=read_context(run)
        current=core["run"]
        if (current.get("run_id")!=run or current.get("incident_id")!=incident
            or current.get("mode")!="DEMO"
            or core.get("production_authorized") is not False
            or details.get("classification")!="SYNTHETIC_LAB_CONTEXT"
            or details.get("run_id")!=run or details.get("root")!=CONFIGS[0][0]
            or details.get("policy")!="DENY" or details.get("production_authorized") is not False
            or gate.binding(incident,run,details["evidence"])!=gate.binding(incident,run,evidence)):
            raise ValueError("target context changed or unverified")
        return details["evidence"]

    def simulate(self,receipt_id,receipt_sha256,*,workflow_id):
        """Trusted local caller supplies actual Temporal workflow identity, not browser input."""
        with self._action_lock:
            if self._fence is None or workflow_id!=self._run:
                raise ValueError("unbound target or foreign workflow")
            if self._state!="DEGRADED":
                return {"status":"UNKNOWN_BLOCKED","production_authorized":False}
            fresh=self._check_context(self._read_context,self._gate,self._incident,self._run,self._evidence)
            reserve_args=(receipt_id,receipt_sha256,self._incident,self._run,fresh,
                          self._fence.scope(),workflow_id,self._policy_port)
            if self._gate.require_named:
                reservation=self._gate.reserve_named_lab_action(
                    *reserve_args,read_permission=self._named_permission_reader)
            else:
                reservation=self._gate.reserve_lab_action(*reserve_args)
            claim=self._fence.claim(reservation)
            if claim["status"]!="CLAIMED_NO_EXECUTION":
                self._state="UNKNOWN_BLOCKED"
                return {"status":"UNKNOWN_BLOCKED","production_authorized":False}
            # Fail closed if interrupted after claim, including before receipt.
            self._state="UNKNOWN_BLOCKED"
            self.delay=.01
            result={"classification":"SYNTHETIC_LAB_ACTION_RECEIPT",
                    "status":"SIMULATED","receipt_id":"ACT-"+uuid.uuid4().hex,
                    "binding":reservation["binding"],"completed_at":now(),
                    "operational_decision":"DENY","executed_on_host":False,
                    "production_authorized":False}
            self._result=json.loads(json.dumps(result))
            self._state="SIMULATED"
            return json.loads(json.dumps(result))

    def simulate_autonomous(self,args,*,workflow_id,consume_verified):
        """Only the fixed target owner may consume Policy and reset this delay."""
        from datetime import datetime,timezone
        with self._action_lock:
            if self._fence is None or workflow_id!=self._run or self._state!="DEGRADED":
                raise ValueError("unbound or consumed autonomous target")
            if self._gate.require_named:
                raise ValueError("autonomous path disabled for named-only episode")
            self._check_context(self._read_context,self._gate,self._incident,self._run,self._evidence)
            self._state="UNKNOWN_BLOCKED"
            consumed=[]
            def consume(a,h,w):
                proof=consume_verified(a,h,w)
                consumed.append(proof)
                return proof
            claim=self._fence.claim_autonomous(args["admission_id"],args["admission_sha256"],
                    args["review_id"],args["plan_sha256"],consume)
            if claim["status"]!="CLAIMED_NO_EXECUTION" or len(consumed)!=1:
                raise ValueError("autonomous target claim blocked")
            proof=consumed[0]
            self.delay=.01
            result={"classification":"SYNTHETIC_LAB_AUTONOMOUS_ACTION_RECEIPT",
                    "status":"SIMULATED","receipt_id":"ACT-"+uuid.uuid4().hex,
                    **args,"binding":proof["binding"],"consumed_at":proof["consumed_at"],
                    "completed_at":datetime.now(timezone.utc).isoformat(),
                    "operational_decision":"DENY","executed_on_host":False,"production_authorized":False}
            self._result=json.loads(json.dumps(result))
            self._state="SIMULATED"
            return json.loads(json.dumps(result))

    def read_action_result(self,receipt_id):
        """Read an existing result without repeating an action."""
        with self._action_lock:
            if self._result is None or self._result["receipt_id"]!=receipt_id:
                raise ValueError("unknown target result")
            return json.loads(json.dumps(self._result))


def measure(app):
    values=[]
    for _ in range(5):
        conn=http.client.HTTPConnection("127.0.0.1",app.server_port,timeout=3)
        try:
            start=time.perf_counter_ns()
            conn.request("GET","/health")
            response=conn.getresponse()
            body=response.read()
            elapsed=(time.perf_counter_ns()-start)/1e6
            if response.status!=200 or body!=b"OK":
                raise RuntimeError("unexpected app response")
            values.append(round(elapsed,3))
        finally:
            conn.close()
    return values

def collect():
    identity=uuid.uuid4().hex
    with ExitStack() as stack, ThreadPoolExecutor(max_workers=2) as pool:
        apps=[]
        for _ in CONFIGS:
            app=stack.enter_context(HTTPServer(("127.0.0.1",0),App))
            if app.server_port in (7770,7777,7790):
                raise RuntimeError("protected port")
            app.delay=0.01
            app.records=[]
            t=threading.Thread(target=app.serve_forever,daemon=True)
            t.start()
            stack.callback(t.join,5)
            stack.callback(app.shutdown)
            apps.append(app)
        before=list(pool.map(measure,apps))
        baseline_time=now()
        for app,config in zip(apps,CONFIGS):
            app.delay=config[-1]
        change_time=now()
        after=list(pool.map(measure,apps))
        incident_time=now()
        batches=[]
        for i,(config,app,b,a) in enumerate(zip(CONFIGS,apps,before,after)):
            root,asset,application,group,user,_=config
            baseline=round(statistics.median(b),3)
            incident=round(statistics.median(a),3)
            if not 0<baseline<incident/2 or len(app.records)!=10:
                raise RuntimeError("measured regression not established")
            base={"resource":root,"source":"multiasset-observed-http","tenant":"synthetic-demo","synthetic":True,"severity":"critical"}
            scope={"asset_id":asset,"application_id":application}
            prefix=identity+"-"+str(i)+"-"
            rows=[]
            for phase,samples,value,at in (("baseline",b,baseline,baseline_time),("incident",a,incident,incident_time)):
                rows.append(dict(base,id=prefix+phase,kind="metric",
                    enterprise=dict(scope,occurred_at=at,measurement={"classification":"MEASURED_SYNTHETIC_LAB","samples_ms":samples,"method":"HTTP_MONOTONIC_MEDIAN_5"}),
                    observation={"metric":"latency_ms","phase":phase,"value":value}))
            rows.append(dict(base,id=prefix+"log",kind="log",enterprise=dict(scope,occurred_at=app.records[-1]["at"],group_id=group,user_id=user,message="Lab HTTP log: ten requests completed with status 200; synthetic client identity")))
            rows.append(dict(base,id=prefix+"event",kind="event",enterprise=dict(scope,occurred_at=change_time,message="Controlled response delay applied to isolated lab application")))
            batches.append(rows)
        return batches

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None

def smoke(origin):
    if not re.fullmatch(r"http://127\.0\.0\.1:[0-9]{4,5}",origin) or int(origin.rsplit(":",1)[1]) in (7770,7777,7790):
        raise ValueError("isolated origin required")
    opener=build_opener(ProxyHandler({}),NoRedirect())
    def call(path,data=None):
        req=Request(origin+path,data=None if data is None else json.dumps(data).encode(),headers={"Origin":origin,"Content-Type":"application/json"})
        with opener.open(req,timeout=30) as response:
            return json.load(response)
    batches=collect()
    # Exercise exact duplicate delivery through the real ingestion route, not a local mock.
    # Each measured batch still yields four distinct Evidence records and one incident.
    delivered=[rows+[rows[1]] for rows in batches]
    with ThreadPoolExecutor(max_workers=2) as pool:
        created=list(pool.map(lambda rows:call("/api/v1/ingest/create",rows),delivered))
    receipts=[]
    for i,(rows,result) in enumerate(zip(batches,created)):
        core_run=result["core"]["run"]
        run=core_run["run_id"]
        correlation=result["correlation"]
        assert correlation["ingestion"]["received"]==5 and correlation["ingestion"]["unique"]==4
        assert len(correlation["incidents"])==1
        grouped=correlation["incidents"][0]
        assert grouped["alert_count"]==4 and grouped["tenant"]=="synthetic-demo"
        assert grouped["resource"]==CONFIGS[i][0] and grouped["policy"]=="DENY"
        assert grouped["production_authorized"] is False
        assert {e["source"].split(":",1)[0] for e in grouped["evidence"]}=={"metric","log","event"}
        assert {e["event_id"] for e in grouped["evidence"]}=={row["id"] for row in rows}
        assert result==call("/api/v1/ingest/create",delivered[i]),"duplicate replay changed receipt"
        path="/api/v1/incident-context/dynamic?run_id="+run
        context=call(path+"&decision=simulate")
        assert context["core"]["run"]==core_run and context["production_authorized"] is False
        details=context["context"]
        diagnosis=details["diagnosis"]
        assert details["rca"]=="UNKNOWN" and details["policy"]=="DENY"
        assert diagnosis["hypothesis"]=="LATENCY_REGRESSION_OBSERVED" and diagnosis["root_cause"]=="UNKNOWN"
        assert diagnosis["confidence"] is None
        assert len(diagnosis["evidence_ids"])==2 and set(diagnosis["evidence_ids"]) <= {e["evidence_id"] for e in result["stored_evidence"]}
        sim=context["simulation"]
        assert sim["policy_decision"]=="SIMULATE" and sim["operational_decision"]=="DENY" and sim["executed_on_host"] is False
        after=call(path)
        assert after["core"]["run"]==core_run and after["context"]["evidence"]==details["evidence"]
        ent=context["enterprise_context"]
        assert ent["root"]==CONFIGS[i][0] and ent["reported_user_ids"]==[CONFIGS[i][4]]
        assert ent["production_authorized"] is False and ent["causality_established"] is False
        assert len(ent["timeline"])==4
        assert {x["evidence_id"]:x["payload_hash"] for x in ent["timeline"]}=={x["evidence_id"]:x["payload_hash"] for x in result["stored_evidence"]}
        assert {x["node_id"] for x in ent["potential_exposure"]["applications"]}==({P+"APP-PAY",P+"APP-CRM"} if i==0 else {P+"APP-HR"})
        assert {x["id"] for x in ent["document_references"]}==({"ENT-DOC-001","ENT-DOC-003"} if i==0 else {"ENT-DOC-004"})
        for row in rows[:2]:
            match=next(x for x in ent["timeline"] if x["event_id"]==row["id"])
            assert match["measurement"]==row["enterprise"]["measurement"] and match["observation"]==row["observation"]
        assert context["copilot"]["sources"]==context["context"]["evidence"]
        receipts.append({"run_id":run,"incident_id":core_run["incident_id"],"resource":ent["root"],"application":CONFIGS[i][2],"baseline_ms":rows[0]["observation"]["value"],"incident_ms":rows[1]["observation"]["value"],"evidence_count":4,
            "received_signals":correlation["ingestion"]["received"],"unique_signals":correlation["ingestion"]["unique"],"grouped_incidents":len(correlation["incidents"]),
            "signal_kinds":sorted({e["source"].split(":",1)[0] for e in grouped["evidence"]}),"rca_hypothesis":diagnosis["hypothesis"],"root_cause":diagnosis["root_cause"],"confidence":diagnosis["confidence"],"rca_evidence_ids":diagnosis["evidence_ids"],
            "policy_decision":sim["policy_decision"],"operational_decision":sim["operational_decision"],"host_execution":False,"replay_unchanged":True,
            "evidence_sha256":{e["evidence_id"]:e["payload_hash"] for e in result["stored_evidence"]},
            "potential_application_ids":sorted(x["node_id"] for x in ent["potential_exposure"]["applications"])})
    assert receipts[0]["run_id"]!=receipts[1]["run_id"]
    print(json.dumps({"classification":"MULTIASSET_MEASURED_SYNTHETIC_LAB","result":"PASS","incidents":receipts,"production_authorized":False}))

if __name__=="__main__":
    if len(sys.argv)!=2: raise SystemExit("usage: poc-multiasset-observed.py ORIGIN")
    smoke(sys.argv[1])
