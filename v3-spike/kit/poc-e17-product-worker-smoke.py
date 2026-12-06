"""Disposable target-owned E17 campaign using the actual containerized Worker.

The existing vertical lab adapters require loopback. Four local HTTP relays
expose only their enumerated routes to fixed isolated Compose service names.
No caller-supplied destination, shell execution, host port, or production target.
"""
import asyncio
from contextlib import ExitStack,contextmanager,closing
import hmac
import hashlib
import http.client
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import runpy
import sys
import threading
import stat
import sqlite3
from temporalio.api.enums.v1 import EventType
from temporalio.client import Client

execute=runpy.run_path(str(Path(__file__).with_name('poc-temporal-e17-smoke.py')))["execute"]
TOKEN=os.environ["AIOPS_INTERNAL_TOKEN"]
ACTIVITY_TOKEN=os.environ["V3_E17_ACTIVITY_TOKEN"]
PORTS={
    18110:("core",810,{"GET":r"/api/noc/(?:runs/RUN-[A-F0-9]{16}(?:/e17-receipt)?|incident-catalog)","POST":r"/api/(?:incidents|runs|runs/RUN-[A-F0-9]{16}/gates)"}),
    18111:("twin",811,{"GET":r"/api/twin/(?:graph|impact/(?:NODE-CI-ROOT|NODE-CI-ENT-APP-PAY|NODE-CI-ENT-DNS-PAR))"}),
    18112:("evidence",812,{"GET":r"/api/evidence\?run_id=RUN-[A-F0-9]{16}&limit=20","POST":r"/api/evidence"}),
    18113:("policy",813,{"POST":r"/api/policy/check"}),
}
MODEL_PORTS={18114:("v3-e28-a",11434,{"GET":r"/api/(?:tags|version)","POST":r"/v1/chat/completions"}),
             18115:("v3-e28-c",11434,{"GET":r"/api/(?:tags|version)","POST":r"/v1/chat/completions"})}
def require(ok,msg):
    if not ok: raise AssertionError(msg)

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def reply(self,status,data):
        self.send_response(status)
        self.send_header("Content-Type","application/json")
        self.send_header("Content-Length",str(len(data)))
        self.end_headers()
        self.wfile.write(data)
    def body(self):
        size=int(self.headers.get("Content-Length","0"))
        if not 0<size<=65536: raise ValueError("bounded body required")
        return self.rfile.read(size)

class Relay(Handler):
    def do_GET(self): self.forward("GET")
    def do_POST(self): self.forward("POST")
    def forward(self,method):
        try:
            model_relay=self.server.server_port in MODEL_PORTS
            host,port,routes=(MODEL_PORTS if model_relay else PORTS)[self.server.server_port]
            if not re.fullmatch(routes.get(method,r"(?!)"),self.path):
                raise ValueError("unsupported route")
            headers={"Accept":"application/json","Content-Type":"application/json"}
            auth=self.headers.get("Authorization")
            if host=="core":
                if not hmac.compare_digest(auth or "","Bearer "+TOKEN):
                    raise ValueError("internal token required")
                headers["Authorization"]=auth
            body=self.body() if method=="POST" else None
            if host=="core" and method=="POST" and self.path.endswith("/gates"):
                # Never turn the isolated relay into a generic legacy gate writer.
                from core_read import read_run
                rid=self.path.split("/")[3]
                canonical=read_run(self.server.server_port,TOKEN,rid)["run"]
                payload=json.loads(body)
                if (canonical["mode"]!="DEMO"
                        or not re.fullmatch(r"INC-CI-INGEST-[a-f0-9]{32}",canonical["incident_id"])
                        or type(payload) is not dict or set(payload)!={"stage","evidence_ids"}
                        or payload["stage"]!="POLICY"
                        or type(payload["evidence_ids"]) is not list
                        or not 1<=len(payload["evidence_ids"])<=20
                        or not all(isinstance(e,str) and re.fullmatch(r"EVD-[A-F0-9]{16}",e)
                                   for e in payload["evidence_ids"])
                        or len(set(payload["evidence_ids"]))!=len(payload["evidence_ids"])):
                    raise ValueError("unverified synthetic Policy relay")
                body=json.dumps(payload,allow_nan=False).encode("utf-8")
            if model_relay and method=="POST":
                request=json.loads(body)
                expected="qwen2.5:0.5b-instruct" if self.server.server_port==18114 else "qwen2.5:7b-instruct"
                if request.get("model")!=expected or request.get("stream",False) is not False:
                    raise ValueError("fixed nonstreaming model required")
            conn=http.client.HTTPConnection(host,port,timeout=125 if model_relay else 5)
            try:
                conn.request(method,self.path,body=body,headers=headers)
                response=conn.getresponse()
                raw=response.read(65537)
                if len(raw)>65536 or 300<=response.status<400:
                    raise ValueError("unverified upstream")
                self.reply(response.status,raw)
            finally: conn.close()
        except Exception:
            self.reply(503,b'{"policy":"DENY"}')

async def verify_scheduled(args):
    """Independently check the immutable scheduled activity before local reset."""
    client=await asyncio.wait_for(Client.connect("temporal:7233"),timeout=5)
    history=await asyncio.wait_for(client.get_workflow_handle(args["workflow_id"]).fetch_history(),timeout=5)
    starts=[e.workflow_execution_started_event_attributes for e in history.events if e.event_type==EventType.EVENT_TYPE_WORKFLOW_EXECUTION_STARTED]
    scheduled=[e.activity_task_scheduled_event_attributes for e in history.events if e.event_type==EventType.EVENT_TYPE_ACTIVITY_TASK_SCHEDULED]
    require(history.workflow_id==args["workflow_id"] and 1<=len(history.events)<=64 and len(starts)==len(scheduled)==1,
            "unverified scheduled workflow")
    start,action=starts[0],scheduled[0]
    require(start.workflow_type.name=="E17ProductRecoveryWorkflow" and start.task_queue.name=="aiops-v3-boundary"
            and action.activity_type.name=="v3_e17_reset_lab_http_delay" and action.task_queue.name=="aiops-v3-boundary"
            and action.retry_policy.maximum_attempts==1,"wrong scheduled activity")
    approval={k:args[k] for k in ("receipt_id","receipt_sha256")}
    require(await client.data_converter.decode(start.input.payloads)==[approval]
            and await client.data_converter.decode(action.input.payloads)==[approval],"wrong scheduled approval")
    require(not any(e.event_type in (EventType.EVENT_TYPE_ACTIVITY_TASK_COMPLETED,EventType.EVENT_TYPE_WORKFLOW_EXECUTION_COMPLETED,
                EventType.EVENT_TYPE_ACTIVITY_TASK_FAILED,EventType.EVENT_TYPE_WORKFLOW_EXECUTION_FAILED)
                for e in history.events),"terminal execution cannot act")

class Reset(Handler):
    def do_POST(self):
        if not hmac.compare_digest(self.headers.get("Authorization",""),"Bearer "+ACTIVITY_TOKEN):
            self.reply(401,b'{"policy":"DENY"}')
            return
        try:
            if self.path!="/internal/e17/reset": raise ValueError("unsupported route")
            args=json.loads(self.body())
            if set(args)!={"workflow_id","receipt_id","receipt_sha256"} or args["workflow_id"]!=self.server.rid:
                raise ValueError("wrong workflow")
            asyncio.run(verify_scheduled(args))
            result=self.server.target.simulate(args["receipt_id"],args["receipt_sha256"],workflow_id=args["workflow_id"])
            if result.get("status")!="SIMULATED": raise ValueError("blocked replay")
            self.reply(200,json.dumps(result,sort_keys=True).encode())
        except Exception:
            self.reply(409,b'{"policy":"DENY"}')

async def verify_autonomous_scheduled(args):
    from worker.v3_autonomous_contract import WORKFLOW,ACTIVITY,validate_admission
    admission={k:v for k,v in args.items() if k!="workflow_id"}
    validate_admission(admission)
    client=await asyncio.wait_for(Client.connect("temporal:7233"),timeout=5)
    history=await asyncio.wait_for(client.get_workflow_handle(args["workflow_id"]).fetch_history(),timeout=5)
    starts=[e.workflow_execution_started_event_attributes for e in history.events if e.event_type==EventType.EVENT_TYPE_WORKFLOW_EXECUTION_STARTED]
    scheduled=[e.activity_task_scheduled_event_attributes for e in history.events if e.event_type==EventType.EVENT_TYPE_ACTIVITY_TASK_SCHEDULED]
    require(history.workflow_id==args["workflow_id"] and 1<=len(history.events)<=64 and len(starts)==len(scheduled)==1,
            "unverified autonomous workflow")
    start,action=starts[0],scheduled[0]
    require(start.workflow_type.name==WORKFLOW and start.task_queue.name=="aiops-v3-boundary"
            and action.activity_type.name==ACTIVITY and action.task_queue.name=="aiops-v3-boundary"
            and action.retry_policy.maximum_attempts==1,"wrong autonomous activity")
    require(await client.data_converter.decode(start.input.payloads)==[admission]
            and await client.data_converter.decode(action.input.payloads)==[admission],"wrong scheduled admission")
    require(not any(e.event_type in (EventType.EVENT_TYPE_ACTIVITY_TASK_COMPLETED,EventType.EVENT_TYPE_WORKFLOW_EXECUTION_COMPLETED,
                EventType.EVENT_TYPE_ACTIVITY_TASK_FAILED,EventType.EVENT_TYPE_WORKFLOW_EXECUTION_FAILED)
                for e in history.events),"terminal execution cannot act")

class AutonomousReset(Handler):
    """Separate CI-only target owner; never registered by the HITL campaign."""
    def do_POST(self):
        from worker.v3_autonomous_contract import PROFILE,validate_admission
        if os.environ.get("AIOPS_LAB_AUTONOMY_PROFILE")!=PROFILE:
            self.reply(404,b'{"policy":"DENY"}');return
        context=os.environ.get("V3_LAB_POLICY_CONTEXT_TOKEN","")
        consumer=os.environ.get("V3_LAB_POLICY_CONSUMER_TOKEN","")
        if (not all(re.fullmatch(r"[a-f0-9]{64}",v) for v in (context,consumer,ACTIVITY_TOKEN))
                or len({context,consumer,ACTIVITY_TOKEN,TOKEN})!=4):
            self.reply(503,b'{"policy":"DENY"}');return
        if self.path not in ("/internal/e17/admission-input","/internal/e17/autonomous-reset"):
            self.reply(404,b'{"policy":"DENY"}');return
        token=context if self.path.endswith("/admission-input") else ACTIVITY_TOKEN
        if not hmac.compare_digest(self.headers.get("Authorization",""),"Bearer "+token):
            self.reply(401,b'{"policy":"DENY"}');return
        try:
            raw=self.body()
            if len(raw)>4096:raise ValueError("oversized autonomous request")
            args=json.loads(raw)
            if self.path.endswith("/admission-input"):
                if set(args)!={"review_id"} or args["review_id"]!=self.server.review_id:
                    raise ValueError("foreign review")
                result=self.server.load_verified(args["review_id"])
            else:
                if args.get("workflow_id")!=self.server.rid:raise ValueError("foreign workflow")
                admission={k:v for k,v in args.items() if k!="workflow_id"}
                validate_admission(admission)
                if admission["review_id"]!=self.server.review_id:raise ValueError("foreign review")
                asyncio.run(verify_autonomous_scheduled(args))
                def consume(a,h,w):
                    status,proof=post("policy",813,"/internal/lab-autonomy/consume",
                                     {"admission_id":a,"admission_sha256":h,"workflow_id":w},consumer)
                    require(status==200,"Policy consumption refused")
                    return proof
                result=self.server.target.simulate_autonomous(admission,workflow_id=args["workflow_id"],consume_verified=consume)
            self.reply(200,json.dumps(result,sort_keys=True).encode())
        except Exception:
            self.reply(409,b'{"policy":"DENY"}')

@contextmanager
def serve(address,handler,**attributes):
    with ThreadingHTTPServer(address,handler) as server:
        for name,value in attributes.items(): setattr(server,name,value)
        thread=threading.Thread(target=server.serve_forever)
        thread.start()
        try: yield server
        finally:
            server.shutdown()
            thread.join(5)
            require(not thread.is_alive(),"server leaked")

def post(host,port,path,args,token=TOKEN):
    conn=http.client.HTTPConnection(host,port,timeout=20)
    try:
        conn.request("POST",path,body=json.dumps(args),headers={"Authorization":"Bearer "+token,"Content-Type":"application/json"})
        response=conn.getresponse()
        data=response.read(65537)
        require(len(data)<=65536,"oversized response")
        return response.status,json.loads(data)
    finally: conn.close()

async def submit(client,target,rid,approval,*,scoped=None):
    path="/api/v3/lab/e17/start/"+rid
    with serve(("0.0.0.0",816),Reset,target=target,rid=rid):
        require(post("worker",815,path,approval,"invalid")[0]==401,"unauthenticated Worker start accepted")
        require(post("worker",815,"/api/v3/lab/e17/start/bad",approval)[0]==422,"invalid run accepted")
        require(post("worker",815,path,{**approval,"command":"OTHER"})[0]==422,"generic action accepted")
        require(post("127.0.0.1",816,"/internal/e17/reset",{"workflow_id":rid,**approval},"invalid")[0]==401,"unauthenticated target accepted")
        require(post("127.0.0.1",816,"/internal/e17/reset",{"workflow_id":"RUN-0000000000000000",**approval},ACTIVITY_TOKEN)[0]==409,"foreign workflow accepted")
        require(post("127.0.0.1",816,"/internal/e17/reset",{"workflow_id":rid,**approval,"receipt_sha256":"0"*64},ACTIVITY_TOKEN)[0]==409,"bad receipt accepted")
        require(target.delay==.12,"negative test changed target")
        if scoped is None:
            status,submission=await asyncio.to_thread(post,"worker",815,path,approval)
            require(status==200 and submission=={"classification":"V3_E17_PRODUCT_WORKER_SUBMITTED",
                "workflow_id":rid,"run_id":rid,"executor":"temporal","production_authorized":False},"unverified submission")
        else:
            submission=await asyncio.to_thread(scoped.submit,rid,approval)
            require(submission=={"run_id":rid,"state":"SUBMITTED","disposition":"ATTEMPTED",
                "verification":"UNKNOWN","operational_decision":"DENY",
                "production_authorized":False,"automatic_retry":False},"unverified scoped submission")
        handle=client.get_workflow_handle(rid)
        receipt=await asyncio.wait_for(handle.result(),timeout=80)
        history=await asyncio.wait_for(handle.fetch_history(),timeout=10)
        started=[e.workflow_execution_started_event_attributes for e in history.events if e.event_type==EventType.EVENT_TYPE_WORKFLOW_EXECUTION_STARTED]
        activities=[e.activity_task_started_event_attributes for e in history.events if e.event_type==EventType.EVENT_TYPE_ACTIVITY_TASK_STARTED]
        require(len(started)==len(activities)==1 and started[0].workflow_type.name=="E17ProductRecoveryWorkflow"
                and started[0].task_queue.name=="aiops-v3-boundary" and activities[0].attempt==1
                and re.fullmatch(r"aiops-v3-[a-f0-9]{32}",activities[0].identity),"not the actual product Worker identity")
        require(post("worker",815,path,approval)[0]==409,"workflow replay accepted")
        require(post("127.0.0.1",816,"/internal/e17/reset",{"workflow_id":rid,**approval},ACTIVITY_TOKEN)[0]==409,"target replay accepted")
        require(target.delay==.01,"target did not recover")
        return receipt

def audit_root():
    root=Path("/audit")
    info=root.lstat()
    require(root.resolve()==root and stat.S_ISDIR(info.st_mode) and info.st_uid==os.getuid()
            and not info.st_mode&0o077,"private audit volume required")
    return root

def gate_snapshot(gate,receipt):
    binding=receipt["binding"]
    approved=gate.read_receipt(binding["receipt_id"])
    record=approved["record"]
    require(approved["receipt_sha256"]==binding["receipt_sha256"] and record["decision"]=="SIMULATE_ONLY"
            and record["lab_action"]==binding["lab_action"] and record["context_sha256"]==binding["context_sha256"],
            "unverified stored approval")
    with closing(gate.clock.connect()) as db:
        decisions=db.execute("SELECT receipt_id,payload,payload_hash FROM hitl_decision_receipts ORDER BY receipt_id").fetchall()
        reservations=db.execute("SELECT run_id,receipt_id,target_id,payload,payload_hash FROM hitl_lab_reservations ORDER BY run_id").fetchall()
    require(len(decisions)==2 and len(reservations)==1,"unexpected audit cardinality")
    for identity,payload,digest in decisions:
        checked=gate.read_receipt(identity)
        require(checked["receipt_sha256"]==digest and checked["record"]==json.loads(payload),"decision changed")
    require({json.loads(r[1])["decision"] for r in decisions}=={"DENY","SIMULATE_ONLY"},"decision set changed")
    rid,hid,tid,payload,digest=reservations[0]
    saved=json.loads(payload)
    require((rid,hid,tid)==(binding["run_id"],binding["receipt_id"],binding["lab_action"]["target_id"])
            and saved["binding"]==binding and gate._hash(saved)==digest and saved["action_authorized"] is False
            and saved["operational_decision"]=="DENY" and saved["production_authorized"] is False,"reservation changed")
    return {"decision_count":2,"reservation_count":1,"audit_sha256":hashlib.sha256(
        json.dumps([decisions,reservations],sort_keys=True,separators=(",",":")).encode()).hexdigest(),
        "reservation_sha256":digest,"target_id":tid}

async def audit_recreated(report,root):
    from enterprise_clock import EnterpriseClock
    from hitl_demo import DurableApprovalGate
    from lab_context import dynamic_context
    fixture=runpy.run_path(str(Path(__file__).with_name("poc-multiasset-observed.py")))
    require(report["activity_executor"]=="V3_PRODUCT_WORKER" and report["production_authorized"] is False,
            "invalid original report")
    receipt=report["action_receipt"]
    binding=receipt["binding"]
    rid,inc=binding["run_id"],binding["incident_id"]
    client=await asyncio.wait_for(Client.connect("temporal:7233"),timeout=10)
    stored=await asyncio.wait_for(client.get_workflow_handle(rid).result(),timeout=10)
    require(stored==receipt and hashlib.sha256(json.dumps(stored,sort_keys=True,separators=(",",":")).encode()).hexdigest()==report["action_receipt_sha256"],
            "historical receipt changed")
    require((root/"temporal-e17"/"enterprise-e2"/"world.sqlite3").is_file(),"audit database missing")
    gate=DurableApprovalGate(EnterpriseClock(root/"temporal-e17"))
    before=gate_snapshot(gate,receipt)
    require(before==report["target_audit"],"audit lost or changed after recreation")
    def read_context(run):
        return dynamic_context(18110,TOKEN,run,18111,18112,"NODE-CI-ROOT",include_signals=True,multiasset=True)
    _,context=read_context(rid)
    refs=context["evidence"]
    # Re-open the existing immutable reservation, never a new action.
    reservation=gate.reserve_lab_action(binding["receipt_id"],binding["receipt_sha256"],inc,rid,refs,
                                        binding["lab_action"],rid,18113)
    require(reservation["disposition"]=="ALREADY_RESERVED_BLOCKED" and reservation["reservation_sha256"]==before["reservation_sha256"],
            "consumed reservation reopened")
    with fixture["LabRecoveryTarget"]() as target:
        thread=threading.Thread(target=target.serve_forever)
        thread.start()
        try:
            target.inject_fault()
            scope=target.bind(gate,inc,rid,refs,read_context=read_context,policy_port=18113)
            require(scope["target_id"]!=before["target_id"],"recreated target identity reused")
            baseline=fixture["measure"](target)
            try:
                target.simulate(binding["receipt_id"],binding["receipt_sha256"],workflow_id=rid)
            except ValueError:
                pass
            else:
                raise AssertionError("old approval accepted by new incarnation")
            observed=fixture["measure"](target)
            require(target.delay==.12 and len(target.records)==10 and min(baseline+observed)>=100,
                    "replay changed recreated target")
        finally:
            target.shutdown()
            thread.join(5)
            require(not thread.is_alive(),"target leaked")
    require(gate_snapshot(gate,receipt)==before,"recreated audit mutated")
    return {"classification":"V3_E17_RECREATED_TARGET_AUDIT","result":"PASS","run_id":rid,
            "historical_receipt_sha256":report["action_receipt_sha256"],"audit":before,
            "new_target_id":scope["target_id"],"old_approval_rejected":True,"reservation_replay_blocked":True,
            "http_requests":10,"minimum_degraded_ms":min(baseline+observed),"production_authorized":False}

def sqlite_audit_projection(db):
    require(db.execute("PRAGMA integrity_check").fetchall()==[("ok",)],"invalid SQLite audit")
    require(db.execute("PRAGMA foreign_key_check").fetchall()==[],"invalid SQLite foreign keys")
    expected={"activity", "case_knowledge", "corpus", "episodes", "hitl_decision_receipts", "hitl_lab_reservations", "journal", "knowledge", "measured", "parametric_profile", "parametric_ticks", "scenarios", "technical", "triage"}
    actual={row[0] for row in db.execute("SELECT name FROM sqlite_schema WHERE type='table'")}
    require(actual==expected,"unexpected SQLite audit tables")
    rows=list(db.iterdump())
    require(sum(len(row) for row in rows)<=4*1024**2,"oversized audit projection")
    return hashlib.sha256(json.dumps(rows,separators=(",",":")).encode()).hexdigest()


async def restore_episode_audit(gate_root, report):
    """Restore a finished synthetic episode into a private, distinct SQLite file.

    This is an isolated audit/readback and replay-refusal test, never a restored
    authority or execution path. It does not attest an atomic cross-store backup.
    """
    from enterprise_clock import EnterpriseClock
    from hitl_demo import DurableApprovalGate
    original=gate_root/"temporal-e17"/"enterprise-e2"/"world.sqlite3"
    info=original.lstat()
    require(original.resolve()==original and stat.S_ISREG(info.st_mode)
            and info.st_uid==os.getuid() and info.st_nlink==1 and not info.st_mode&0o077
            and 0<info.st_size<=4*1024**2,"invalid source audit")
    with closing(sqlite3.connect(original.as_uri()+"?mode=ro",uri=True)) as src:
        pre_open_sha=sqlite_audit_projection(src)
    gate=DurableApprovalGate(EnterpriseClock(gate_root/"temporal-e17"))
    with closing(sqlite3.connect(original.as_uri()+"?mode=ro",uri=True)) as src:
        require(sqlite_audit_projection(src)==pre_open_sha,"opening source audit mutated projection")
    receipt=report["action_receipt"]
    binding=receipt["binding"]
    business=report["ingestion_policy_audit"]
    rid=report["workflow_id"]
    refs=report["verification"]["original_evidence"]
    require(rid==binding["run_id"]==binding["workflow_id"]==business["run_id"]
            and binding["incident_id"]==business["incident_id"]
            and {e["evidence_id"]:e["payload_hash"] for e in refs}==business["evidence_sha256"]
            and gate.binding(binding["incident_id"],rid,refs)==binding["context_sha256"],
            "business/HITL context mismatch")
    before=gate_snapshot(gate,receipt)
    with closing(gate.clock.connect()) as db:
        records=[json.loads(row[0]) for row in db.execute("SELECT payload FROM hitl_decision_receipts")]
    require(len(records)==2 and all(rec["run_id"]==rid
            and rec["incident_id"]==binding["incident_id"]
            and rec["context_sha256"]==binding["context_sha256"]
            and rec["evaluated_context_sha256"]==binding["context_sha256"]
            and rec["lab_action"]==binding["lab_action"] for rec in records),
            "foreign decision in audit")
    restored=gate_root/"restored-hitl"
    restored.mkdir(mode=0o700,exist_ok=False)
    folder=restored/"temporal-e17"/"enterprise-e2"
    folder.mkdir(mode=0o700,parents=True,exist_ok=False)
    dest=folder/"world.sqlite3"
    fd=os.open(dest,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    os.close(fd)
    with closing(sqlite3.connect(original.as_uri()+"?mode=ro",uri=True)) as src:
        source_sha=sqlite_audit_projection(src)
        require(source_sha==pre_open_sha,"source audit mutated before backup")
        with closing(sqlite3.connect(dest)) as dst:
            src.backup(dst)
            require(sqlite_audit_projection(dst)==source_sha,"restored SQLite projection differs")
        require(sqlite_audit_projection(src)==source_sha,"backup mutated source")
    require(not original.samefile(dest) and 0<dest.stat().st_size<=4*1024**2,"restore identity mismatch")
    backup_sha=hashlib.sha256(dest.read_bytes()).hexdigest()
    result=await audit_recreated({**report,"target_audit":before},restored)
    require(result["result"]=="PASS" and result["run_id"]==rid
            and result["audit"]==before and result["old_approval_rejected"] is True
            and result["reservation_replay_blocked"] is True,"restored audit replay accepted")
    with closing(sqlite3.connect(dest.as_uri()+"?mode=ro",uri=True)) as dst:
        require(sqlite_audit_projection(dst)==source_sha,"restored readback mutated audit")
    with closing(sqlite3.connect(original.as_uri()+"?mode=ro",uri=True)) as src:
        require(sqlite_audit_projection(src)==source_sha,"restore mutated original audit")
    return {"classification":"V3_E17_HITL_SQLITE_ISOLATED_RESTORE","result":"PASS",
            "run_id":rid,"incident_id":binding["incident_id"],
            "policy_record_sha256":business["record_sha256"],
            "approval_receipt_id":binding["receipt_id"],"approval_receipt_sha256":binding["receipt_sha256"],
            "action_receipt_sha256":report["action_receipt_sha256"],"audit":before,
            "sqlite_projection_sha256":source_sha,"backup_sha256":backup_sha,
            "distinct_file":True,"source_unchanged":True,"old_approval_rejected":True,
            "reservation_replay_blocked":True,"atomic_multistore_recovery":False,
            "production_authorized":False}


def authority_backup(control, destination):
    """Test-only offline SQLite copy; never include the witness in a restore."""
    from collector_lab_config import paths, maintenance_lock, private_file, exclusive_file
    from authority_restore_guard_candidate import snapshot
    lock, authority_dir, _ = paths(control)
    source = authority_dir / 'authority.db'
    with maintenance_lock(lock):
        private_file(source)
        exclusive_file(destination)
        with closing(sqlite3.connect(source.as_uri()+'?mode=ro', uri=True)) as src:
            with closing(sqlite3.connect(destination)) as dst:
                src.backup(dst)
                require(dst.execute('PRAGMA integrity_check').fetchone()==('ok',),
                        "authority backup integrity")
                expected=snapshot(src)
                require(snapshot(dst)==expected,"authority backup differs")
        private_file(destination)
    return destination, expected


def prove_authority_restore(control, backups, reports, token):
    """Physical replacements in this disposable target, with unchanged LAB witness."""
    from collector_lab_config import paths, maintenance_lock, private_file, activation
    from authority_restore_guard_candidate import snapshot
    from authority_guard_operations_candidate import AdmissionIdentity, lookup_receipt
    from collector_rearm_verify import ArchivedAdmissionRejected
    from collector_archived_rearm import rearm_lab_measurement, worker_action
    from e17_readback import read_worker_receipt
    from lab_context import dynamic_context
    from collector_receipt import digest
    lock, authority_dir, witness_dir=paths(control)
    authority=authority_dir/'authority.db'
    witness=witness_dir/'witness.db'
    current, current_digest=authority_backup(control, control/'authority-restore-qa'/'current.db')
    require(len(backups)==2 and len({d for _,d in backups}|{current_digest})==3,
            "restore generation digests must differ")
    def witness_read():
        private_file(witness)
        with closing(sqlite3.connect(witness.as_uri()+'?mode=ro',uri=True)) as w:
            return w.execute('SELECT state,digest,lease FROM guard WHERE id=1').fetchone()
    def archive_hashes():
        directory=lock/'admission-archive'
        files=sorted(directory.iterdir())
        for file in files: private_file(file)
        return {file.name:hashlib.sha256(file.read_bytes()).hexdigest() for file in files}
    witness_before=witness_read()
    require(witness_before==('READY',current_digest,None),"current witness mismatch")
    witness_bytes=hashlib.sha256(witness.read_bytes()).hexdigest()
    archive_before=archive_hashes()
    require(len(archive_before)==4,"expected two admissions and two comparisons")
    def replace(source, expected):
        with maintenance_lock(lock):
            private_file(source)
            private_file(authority)
            require(all(not Path(str(authority)+suffix).exists()
                        for suffix in ('-wal','-shm','-journal')),"authority has sidecars")
            with closing(sqlite3.connect(source.as_uri()+'?mode=ro',uri=True)) as a:
                require(snapshot(a)==expected,"restore input changed")
            os.replace(source,authority)
            fd=os.open(authority_dir,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
            try: os.fsync(fd)
            finally: os.close(fd)
            private_file(authority)
    rejected=[]
    try:
        for generation,(source,expected) in enumerate(backups):
            replace(source,expected)
            with closing(sqlite3.connect(authority.as_uri()+'?mode=ro',uri=True)) as a:
                require(snapshot(a)==expected and a.execute(
                    'SELECT generation,state FROM collector_fence').fetchone()==(generation,'ARMED'),
                    "stale authority did not physically restore")
            require(witness_read()==witness_before,"witness changed during stale restore")
            try:
                with activation(control):
                    raise AssertionError("stale authority activated")
            except ValueError as exc:
                require(str(exc)=="unsafe LAB collector configuration","unexpected activation failure")
            rejected.append(generation)
    finally:
        replace(current,current_digest)
    verified=[]
    dependency_readback=[]
    with activation(control) as guard:
        for report in reports:
            binding=report['collector_binding']
            identity=AdmissionIdentity(tuple(binding['scope']),token,binding['generation'],
                                       binding['episode'],binding['batch'])
            with guard['authority']() as a, guard['witness']() as w:
                history=lookup_receipt(a,w,identity)
                require(history==report['collector_history'] and snapshot(a)==current_digest,
                        "restored authority history differs")
                require(a.execute('SELECT generation,state FROM collector_fence').fetchone()==(2,'ARMED')
                        and a.execute('SELECT COUNT(*) FROM collector_history').fetchone()==(2,),
                        "restored authority state differs")
                archive_binding=dict(binding,run_id=history['run_id'],
                                     receipt_sha256=history['receipt_sha256'])
                require(digest(guard['admission_archive'].load(archive_binding))==history['receipt_sha256'],
                        "archived admission does not match restored authority")
            # Independently re-read the real dependencies after the physical restore.
            # Do not rerun Verify: its freshness window has intentionally elapsed.
            rid=history['run_id']
            comparison=history['comparison_run_id']
            envelope=worker_action(lambda r:read_worker_receipt(18110,TOKEN,r),rid)
            require(envelope['action_receipt_sha256']==report['action_receipt_sha256']
                    and envelope['action_receipt']==report['action_receipt'],"Worker receipt changed")
            require(guard['admission_archive'].select_comparison(archive_binding,envelope['action_receipt'])
                    ==comparison,"archived comparison changed")
            for run in (rid,comparison):
                core,context=dynamic_context(18110,TOKEN,run,18111,18112,identity.scope[1],include_signals=True)
                require(core['run']['run_id']==context['run_id']==run and core['run']['mode']=='DEMO'
                        and context['production_authorized'] is False and context['policy']=='DENY'
                        and len(context['verified_signals'])==len(context['evidence'])>0,
                        "restored dependency readback failed")
            try:
                rearm_lab_measurement(identity,guard=guard,archive=guard['admission_archive'],
                    core_port=18110,core_token=TOKEN,twin_port=18111,evidence_port=18112)
            except ArchivedAdmissionRejected as exc:
                require(str(exc)=='archived admission cannot rearm',"unexpected replay reason")
                dependency_readback.append({'run_id':rid,'comparison_run_id':comparison,
                    'worker_action_sha256':envelope['action_receipt_sha256'],
                    'core_evidence_twin_readback':True,'rearm_rejection':'ARCHIVED_ADMISSION'})
            else:
                raise AssertionError("restored archived admission rearmed")
            verified.append(history['run_id'])
    require(witness_read()==witness_before and hashlib.sha256(witness.read_bytes()).hexdigest()==witness_bytes
            and archive_hashes()==archive_before,"restore changed witness or archive")
    return {"classification":"V3_E17_COLLECTOR_AUTHORITY_PHYSICAL_RESTORE",
            "result":"PASS","stale_generations_rejected":rejected,
            "restored_generation":2,"verified_runs":verified,
            "dependency_readback":dependency_readback,
            "authority_snapshot_sha256":current_digest,"witness_unchanged":True,
            "archive_unchanged":True,"old_rearm_rejected":True,
            "independent_witness_failure_domain":False,"atomic_multistore_recovery":False,
            "production_authorized":False}


async def guarded_campaign(root,audit):
    """Two real guarded admissions; restart authority handles between episodes."""
    from collector_lab_config import provision_new, activation, private_file
    from authority_guard_operations_candidate import AdmissionIdentity, lookup_receipt
    from collector_archived_rearm import rearm_lab_measurement
    from collector_admission_fence import FenceRejected
    control = audit / 'guarded-campaign'
    control.mkdir(mode=0o700)
    provision_new(control)
    token_file = control / 'collector-control' / 'collector.token'
    private_file(token_file)
    collector_token = token_file.read_text().strip()
    reports = []
    restore_root=control/'authority-restore-qa'
    restore_root.mkdir(mode=0o700)
    backups=[]
    for generation in range(2):
        backups.append(authority_backup(control,restore_root/('generation-%d.db'%generation)))
        gate_root = control / ('episode-%d' % generation)
        gate_root.mkdir(mode=0o700)
        with activation(control) as guard:
            if generation:
                old = reports[0]['collector_binding']
                prior = AdmissionIdentity(tuple(old['scope']),collector_token,0,old['episode'],old['batch'])
                with guard['authority']() as authority, guard['witness']() as witness:
                    require(lookup_receipt(authority,witness,prior) == reports[0]['collector_history'],
                            "restart lost first history")
                try:
                    rearm_lab_measurement(prior,guard=guard,archive=guard['admission_archive'],
                        core_port=18110,core_token=TOKEN,twin_port=18111,evidence_port=18112)
                except (FenceRejected,ValueError):
                    pass
                else:
                    raise AssertionError("archived admission rearmed again")
            report = await execute(root,"temporal:7233",*PORTS,product_submit=submit,
                gate_root=gate_root,guarded=(guard,collector_token,generation))
            require(report['collector_generation_after']==generation+1,"missing guarded rearm")
            report["hitl_sqlite_restore"]=await restore_episode_audit(gate_root,report)
            reports.append(report)
    with activation(control) as guard:
        for report in reports:
            binding = report['collector_binding']
            admission = AdmissionIdentity(tuple(binding['scope']),collector_token,binding['generation'],
                                          binding['episode'],binding['batch'])
            with guard['authority']() as authority, guard['witness']() as witness:
                require(lookup_receipt(authority,witness,admission)==report['collector_history'],
                        "archived receipt changed")
                require(authority.execute('SELECT generation,state FROM collector_fence').fetchone()==(2,'ARMED'),
                        "final generation not armed")
    runs = {run for report in reports for run in
            (report['workflow_id'],report['verification']['comparison_run_id'])}
    require(len(runs)==4,"episode identities reused")
    authority_restore=prove_authority_restore(control,backups,reports,collector_token)
    return {"classification":"V3_GUARDED_E17_TWO_EPISODE_CAMPAIGN","result":"PASS",
            "episodes":reports,"distinct_runs":4,"authority_restart":True,
            "collector_authority_restore":authority_restore,
            "old_rearm_rejected":True,"production_authorized":False,
            "core_business_stages_qualified":False}


async def autonomous_submit(client,target,rid,proof,load_verified):
    from worker.v3_autonomous_contract import validate_admission,validate_result,WORKFLOW,ACTIVITY
    issuer=os.environ["V3_LAB_POLICY_ISSUER_TOKEN"]
    require(re.fullmatch(r"[a-f0-9]{64}",issuer) and issuer not in (TOKEN,ACTIVITY_TOKEN,
        os.environ["V3_LAB_POLICY_CONSUMER_TOKEN"],os.environ["V3_LAB_POLICY_CONTEXT_TOKEN"]),"distinct issuer required")
    with serve(("0.0.0.0",816),AutonomousReset,target=target,rid=rid,review_id=proof["review_id"],load_verified=load_verified):
        issue="/internal/lab-autonomy/issue"
        start="/api/v3/lab/e17/autonomous-start/"+rid
        status,_=await asyncio.to_thread(post,"policy",813,issue,{"review_id":proof["review_id"]},"invalid")
        require(status==401,"unauthenticated issuance accepted")
        status,grant=await asyncio.to_thread(post,"policy",813,issue,{"review_id":proof["review_id"]},issuer)
        require(status==200,"Policy did not issue admission")
        args={**grant,"review_id":proof["review_id"],"plan_sha256":proof["plan_sha256"]}
        validate_admission(args)
        status,_=await asyncio.to_thread(post,"worker",815,start,args,"invalid")
        require(status==401,"unauthenticated autonomous start accepted")
        status,submission=await asyncio.to_thread(post,"worker",815,start,args)
        require(status==200 and submission=={"classification":"V3_E17_AUTONOMOUS_WORKER_SUBMITTED",
             "run_id":rid,"workflow_id":rid,"executor":"temporal","production_authorized":False},"unverified submission")
        result,events=await autonomous_history(client,rid,args)
        status,_=await asyncio.to_thread(post,"worker",815,start,args)
        require(status==409,"duplicate workflow accepted")
        status,_=await asyncio.to_thread(post,"127.0.0.1",816,"/internal/e17/autonomous-reset",{"workflow_id":rid,**args},ACTIVITY_TOKEN)
        require(status==409,"duplicate target action accepted")
        return result,events


async def autonomous_history(client,rid,args):
    from worker.v3_autonomous_contract import WORKFLOW,ACTIVITY,validate_admission
    validate_admission(args)
    handle=client.get_workflow_handle(rid)
    result=await asyncio.wait_for(handle.result(),timeout=65)
    history=await asyncio.wait_for(handle.fetch_history(),timeout=10)
    def one(kind):
        rows=[e for e in history.events if e.event_type==kind]
        require(len(rows)==1,"unexpected Temporal cardinality")
        return rows[0]
    first=one(EventType.EVENT_TYPE_WORKFLOW_EXECUTION_STARTED)
    scheduled=one(EventType.EVENT_TYPE_ACTIVITY_TASK_SCHEDULED)
    active=one(EventType.EVENT_TYPE_ACTIVITY_TASK_STARTED)
    done=one(EventType.EVENT_TYPE_ACTIVITY_TASK_COMPLETED)
    final=one(EventType.EVENT_TYPE_WORKFLOW_EXECUTION_COMPLETED)
    a=scheduled.activity_task_scheduled_event_attributes
    z=done.activity_task_completed_event_attributes
    require(first.workflow_execution_started_event_attributes.workflow_type.name==WORKFLOW
        and a.activity_type.name==ACTIVITY and a.retry_policy.maximum_attempts==1
        and active.activity_task_started_event_attributes.attempt==1
        and z.scheduled_event_id==scheduled.event_id and z.started_event_id==active.event_id
        and history.events[0]==first and history.events[-1]==final
        and history.workflow_id==rid,"wrong autonomous Temporal history")
    require(await client.data_converter.decode(a.input.payloads)==[args]
        and await client.data_converter.decode(first.workflow_execution_started_event_attributes.input.payloads)==[args]
        and await client.data_converter.decode(z.result.payloads)==[result]
        and await client.data_converter.decode(final.workflow_execution_completed_event_attributes.result.payloads)==[result],
        "autonomous history differs")
    return result,len(history.events)


async def autonomous_learn(envelope,audit,*,second=False):
    from enterprise_clock import EnterpriseClock
    from ai_invocation_ledger import InvocationLedger
    from incident_preaction_review import readback
    from autonomous_resolution_memory import remember,load
    from recovery_verify import verify_recovery,digest
    from lab_context import dynamic_context
    from worker.v3_autonomous_contract import FIELDS
    report,policy=envelope["report"],envelope["policy"]
    rid=report["workflow_id"]
    action=report["action_receipt"]
    args={k:action[k] for k in FIELDS}
    client=await Client.connect("temporal:7233")
    persisted,events=await autonomous_history(client,rid,args)
    require(events==report["history_events"] and persisted==action,"autonomous history changed")
    isolated=audit/("autonomous-2" if second else "autonomous")/"temporal-e17"
    ledger=InvocationLedger(isolated)
    review=readback(ledger,report["review"])
    def context(run):
        return dynamic_context(18110,TOKEN,run,18111,18112,"NODE-CI-ROOT",include_signals=True,multiasset=True)
    def receipt_reader(identity):
        require(identity==persisted["receipt_id"],"foreign receipt")
        return persisted
    v=report["verification"]
    actual=verify_recovery(read_context=context,read_action_receipt=receipt_reader,
        original_run_id=rid,comparison_run_id=v["comparison_run_id"],
        scope=["NODE-CI-ROOT","NODE-CI-ENT-ASSET-PAR","NODE-CI-ENT-APP-PAY"],
        original_refs=v["original_evidence"],comparison_refs=v["comparison_evidence"],
        action_receipt_id=persisted["receipt_id"],action_receipt_sha256=digest(persisted),autonomous=True)
    case=remember(ledger.clock,report,worker=persisted,verification=actual,policy=policy,review=review)
    reopened=load(EnterpriseClock(isolated),case["case_id"])
    require(reopened==case,"learned case did not persist")
    from http_demo import server as gamma_server
    from lab_context import get
    from autonomous_dispatch import Dispatch
    with gamma_server(core_config=(18110,TOKEN,rid),context_config=(18111,18112,"NODE-CI-ROOT",action["binding"]["incident_id"]),
                      enterprise_clock=ledger.clock,policy_port=18113) as gamma:
        thread=threading.Thread(target=gamma.serve_forever,daemon=True)
        thread.start()
        try:
            progress=get(gamma.server_port,"/api/v1/autonomous-progress?run_id="+rid)
            require(progress["state"]=="RECOVERED" and progress["journal"]==report["dispatch"]
                and progress["journal"]==Dispatch(ledger.clock).read(rid)
                and progress["learn"]=={"case":case,"case_sha256":digest(case)}
                and progress["production_authorized"] is False,"GAMMA progress differs from persisted proof")
        finally:
            gamma.shutdown();thread.join(5)
    return {"classification":"V3_AUTONOMOUS_LEARN_READBACK","gamma_progress":progress,"result":"PASS",
        "case":case,"case_sha256":digest(case),"worker_history_readback":True,
        "verification_readback":True,"production_authorized":False,"operational_decision":"DENY"}


async def linked_campaign(root,audit,*,browser=False):
    """Two independent product Worker episodes for a common GAMMA/AI LAB.
    No collector rearm or new action authorization is qualified by this recipe.
    """
    from enterprise_clock import EnterpriseClock
    from hitl_demo import DurableApprovalGate
    from e17_readback import dynamic_recovery, canonical_verification
    control=audit/"linked-campaign"
    control.mkdir(mode=0o700,exist_ok=False)
    reports=[]
    for index,status in enumerate(("RECOVERED","NOT_RECOVERED")):
        gate_root=control/("episode-%d"%index)
        gate_root.mkdir(mode=0o700,exist_ok=False)
        report=await execute(root,"temporal:7233",*PORTS,product_submit=submit,
            gate_root=gate_root,post_action_disturbance=index==1,operator_post=post,operator_browser=browser,
            application_probe=browser and index==0)
        if browser:
            require(report.get('browser_triggered_worker') is True and report.get('browser_verify_match') is True
                    and report.get('browser_command_count')==3 and report.get('browser_capture_count')==8,
                    'missing live browser proof')
        require(report["activity_executor"]=="V3_PRODUCT_WORKER"
                and report["verification"]["status"]==status
                and report["production_authorized"] is False,"unexpected linked verdict")
        gate=DurableApprovalGate(EnterpriseClock(gate_root/"temporal-e17"))
        report["target_audit"]=gate_snapshot(gate,report["action_receipt"])
        with closing(gate.clock.connect()) as db:
            attempts=db.execute("SELECT run_id,receipt_id,receipt_sha256,state FROM e17_submission_attempts").fetchall()
        binding=report["action_receipt"]["binding"]
        require(attempts==[(report["workflow_id"],binding["receipt_id"],binding["receipt_sha256"],"SUBMITTED")],
                "scoped submission journal differs from Worker receipt")
        report["scoped_submission_verified"]=True
        view=dynamic_recovery(18110,TOKEN,18111,18112,"NODE-CI-ROOT",
                              report["workflow_id"],report["verification"]["comparison_run_id"])
        actual=json.loads(canonical_verification(view["verification"]))
        expected=json.loads(canonical_verification(report["verification"]))
        # Diagnostics contain only fixed field labels; never actual receipt values.
        if canonical_verification(actual)!=canonical_verification(expected):
            allowed=("classification","status","original_run_id","comparison_run_id",
                     "action_receipt_id","action_receipt_sha256","original_evidence",
                     "comparison_evidence","recovery_observed_at","measurements",
                     "causality_established","operational_decision","production_authorized")
            fields=[key for key in allowed if json.dumps(actual.get(key),sort_keys=True)
                    !=json.dumps(expected.get(key),sort_keys=True) or (key in actual)!=(key in expected)]
            require(False,"independent product Verify changed fields="+",".join(fields)
                    +" unknown_fields="+str(bool((set(actual)|set(expected))-set(allowed))))
        require(view["worker"]["action_receipt"]==report["action_receipt"],
                "independent Worker receipt changed")
        require(view["worker"]["action_receipt_sha256"]==report["action_receipt_sha256"],
                "independent Worker receipt digest changed")
        reports.append(report)
    runs=[r for ep in reports for r in (ep["workflow_id"],ep["verification"]["comparison_run_id"])]
    refs=[e["evidence_id"] for ep in reports for key in ("original_evidence","comparison_evidence")
          for e in ep["verification"][key]]
    require(len(set(runs))==4 and len(set(refs))==len(refs)
            and len({ep["action_receipt"]["binding"]["incident_id"] for ep in reports})==2
            and len({ep["action_receipt_sha256"] for ep in reports})==2
            and len({ep["target_audit"]["target_id"] for ep in reports})==2,
            "linked episode identity reused")
    if browser:
        probe=reports[0]["application_probe"]
        require(probe["run_id"] not in runs and probe["service_run_id"]==runs[0] and "application_probe" not in reports[1],
                "invalid separate application probe")
    return {"classification":"V3_E17_LINKED_PRODUCT_CAMPAIGN","result":"PASS",
            "episodes":reports,"distinct_runs":4,"application_probe_runs":1 if browser else 0,"production_authorized":False,
            "operational_decision":"DENY","collector_rearm_qualified":False,
            "core_business_stages_qualified":False,"ai_review_linked":False}


async def linked_audit_recreated(campaign,audit):
    """Read both persisted approvals after a target and orchestration restart."""
    require(campaign["classification"]=="V3_E17_LINKED_PRODUCT_CAMPAIGN"
            and campaign["result"]=="PASS" and campaign["distinct_runs"]==4
            and campaign["production_authorized"] is False
            and len(campaign["episodes"])==2,"invalid linked campaign")
    from e17_readback import dynamic_recovery, canonical_verification
    replay=[]
    for index,status in enumerate(("RECOVERED","NOT_RECOVERED")):
        report=campaign["episodes"][index]
        require(report["verification"]["status"]==status
                and report["activity_executor"]=="V3_PRODUCT_WORKER","unexpected verdict")
        gate_root=audit/"linked-campaign"/("episode-%d"%index)
        info=gate_root.lstat()
        require(gate_root.resolve()==gate_root and stat.S_ISDIR(info.st_mode)
                and info.st_uid==os.getuid() and not info.st_mode&0o077,"invalid audit directory")
        proof=await audit_recreated(report,gate_root)
        require(proof["result"]=="PASS" and proof["run_id"]==report["workflow_id"]
                and proof["historical_receipt_sha256"]==report["action_receipt_sha256"]
                and proof["audit"]==report["target_audit"],"linked audit mismatch")
        view=dynamic_recovery(18110,TOKEN,18111,18112,"NODE-CI-ROOT",
                              report["workflow_id"],report["verification"]["comparison_run_id"])
        require(canonical_verification(view["verification"])==canonical_verification(report["verification"])
                and view["worker"]["action_receipt_sha256"]==report["action_receipt_sha256"]
                and view["worker"]["action_receipt"]==report["action_receipt"],"linked Verify mismatch")
        if "application_probe" in report and report["application_probe"].get("ai_invoked") is True:
            from incident_preaction_review import readback
            from ai_invocation_ledger import InvocationLedger
            proof["pre_action_review"]=readback(InvocationLedger(gate_root/"temporal-e17"),
                                              report["application_probe"]["pre_action_review"])
        replay.append({**proof,"verification":status,
                       "comparison_run_id":report["verification"]["comparison_run_id"]})
    require(len({x["run_id"] for x in replay})==2
            and len({x["new_target_id"] for x in replay})==2,"replayed identity reused")
    return {"classification":"V3_E17_LINKED_PRODUCT_AUDIT_RESTART","result":"PASS",
            "episodes":replay,"production_authorized":False,"operational_decision":"DENY",
            "atomic_multistore_recovery":False}


def dns_model_campaign():
    from lab_dns_fixture import DNSFixture
    from dns_measurement import ROOT,record
    from dns_diagnostic import diagnose
    from dns_ai_review import review
    from dns_incident_adapter import observe,bind_live_review
    from core_ingest import create_and_persist
    from lab_context import get,dynamic_context
    from enterprise_context import Graph,normalize
    from datetime import datetime,timezone
    import time
    def stamp():return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    graph=Graph(get(18111,"/api/twin/graph"))
    with DNSFixture() as fixture:
        b=record(fixture.target_id,"baseline",fixture.probe(),stamp())
        time.sleep(1.05);fixture.inject()
        i=record(fixture.target_id,"incident",fixture.probe(),stamp())
        for row in (b,i):graph.validate_signal(ROOT,normalize(row["enterprise"],row["kind"]))
        published=create_and_persist([b,i],18110,TOKEN,18112)
        rid=published["core"]["run"]["run_id"]
        def load_context(ident):
            require(ident==rid,"foreign DNS run")
            return dynamic_context(18110,TOKEN,ident,18111,18112,ROOT,include_signals=True,multiasset=True)
        def load():
            core,details=load_context(rid)
            return diagnose(core,details,Graph(get(18111,"/api/twin/graph")))
        observation,diagnostic,_=observe(load_context,Graph(get(18111,"/api/twin/graph")),
            run_id=rid,tenant_id="synthetic-demo",now=datetime.now(timezone.utc))
        require(diagnostic["state"]=="CANDIDATE_ONLY","missing DNS diagnostic")
        result=review(load,{"endpoint":"http://127.0.0.1:18114/v1/chat/completions","model":"qwen2.5:0.5b-instruct"},
                      {"endpoint":"http://127.0.0.1:18115/v1/chat/completions","model":"qwen2.5:7b-instruct"})
        bridge=bind_live_review(observation,diagnostic,result,load_context,Graph(get(18111,"/api/twin/graph")),
            run_id=rid,tenant_id="synthetic-demo",now=datetime.now(timezone.utc))
        handoff=bridge["handoff"]
        passed=result["state"]=="CANDIDATE_ONLY" and len(result["invocations"])==2 and all(r["status"]=="VALIDATED" for r in result["invocations"])
        passed=passed and handoff["state"]=="CANDIDATE_ONLY" and handoff["resolution_candidate"]=="RESET_LAB_DNS_FIXTURE"
        return {"classification":"V3_DNS_REAL_MODEL_REVIEW","result":"PASS" if passed else "FAIL",
                "diagnostic":diagnostic,"review":result,"adapter_bridge":bridge,
                "worker_executions":0,"controller_restorations":0,"production_authorized":False}

if __name__=="__main__":
    require(os.environ.get("GITHUB_ACTIONS")=="true" and os.getuid()!=0,"disposable nonroot target required")
    require(os.environ.get("AIOPS_V3_E17_TARGET")=="http://e17-target:816"
            and len(TOKEN)>=32 and re.fullmatch(r"[a-f0-9]{64}",ACTIVITY_TOKEN) and ACTIVITY_TOKEN!=TOKEN,"fixed lab profile required")
    root=Path("/tmp/aiops-v3-e17-target-ci")
    root.mkdir(mode=0o700,exist_ok=False)
    with (root/"poc.env").open("x") as f: f.write("V3_LAB_TOKEN="+TOKEN+"\n")
    (root/"poc.env").chmod(0o600)
    audit=audit_root()
    require(sys.argv[1:] in ([],["audit-recreated"],["guarded-campaign"],["linked-campaign"],["linked-browser-campaign"],["linked-audit-recreated"],["autonomous-campaign"],["autonomous-learn"],["autonomous-campaign-2"],["autonomous-learn-2"],["dns-model-review"],["pending-hitl-only"]),"unsupported target mode")
    with ExitStack() as stack:
        for port in PORTS: stack.enter_context(serve(("127.0.0.1",port),Relay))
        if sys.argv[1:] in (["linked-browser-campaign"],["autonomous-campaign"],["autonomous-campaign-2"],["dns-model-review"]):
            for port in MODEL_PORTS: stack.enter_context(serve(("127.0.0.1",port),Relay))
        if sys.argv[1:]==["dns-model-review"]:
            report=dns_model_campaign()
        elif sys.argv[1:]==["pending-hitl-only"]:
            require(not any(audit.iterdir()),"fresh audit volume required")
            gate_root=audit/"linked-campaign"/"episode-0"
            gate_root.mkdir(mode=0o700,parents=True,exist_ok=False)
            def forbidden_action(*_args,**_kwargs):
                raise ValueError("submission disabled in pending-only witness")
            report=asyncio.run(execute(root,"temporal:7233",*PORTS,gate_root=gate_root,
                product_submit=forbidden_action,operator_post=forbidden_action,pending_hitl_only=True))
        elif sys.argv[1:]==["audit-recreated"]:
            report=asyncio.run(audit_recreated(json.load(sys.stdin),audit))
        elif sys.argv[1:]==["guarded-campaign"]:
            require(not any(audit.iterdir()),"fresh audit volume required")
            report=asyncio.run(guarded_campaign(root,audit))
        elif sys.argv[1:] in (["linked-campaign"],["linked-browser-campaign"]):
            require(not any(audit.iterdir()),"fresh audit volume required")
            report=asyncio.run(linked_campaign(root,audit,browser=sys.argv[1:]==["linked-browser-campaign"]))
        elif sys.argv[1:]==["linked-audit-recreated"]:
            report=asyncio.run(linked_audit_recreated(json.load(sys.stdin),audit))
        elif sys.argv[1:] in (["autonomous-learn"],["autonomous-learn-2"]):
            report=asyncio.run(autonomous_learn(json.load(sys.stdin),audit,second=sys.argv[1:]==["autonomous-learn-2"]))
        elif sys.argv[1:] in (["autonomous-campaign"],["autonomous-campaign-2"]):
            gate_root=audit/("autonomous-2" if sys.argv[1:]==["autonomous-campaign-2"] else "autonomous")
            gate_root.mkdir(mode=0o700,exist_ok=False)
            report=asyncio.run(execute(root,"temporal:7233",*PORTS,gate_root=gate_root,application_probe=True,autonomous_submit=autonomous_submit))
        else:
            require(not any(audit.iterdir()),"fresh audit volume required")
            report=asyncio.run(execute(root,"temporal:7233",*PORTS,product_submit=submit,gate_root=audit))
            require(report["activity_executor"]=="V3_PRODUCT_WORKER" and report["verification"]["status"]=="RECOVERED","missing product proof")
            from enterprise_clock import EnterpriseClock
            from hitl_demo import DurableApprovalGate
            gate=DurableApprovalGate(EnterpriseClock(audit/"temporal-e17"))
            report["target_audit"]=gate_snapshot(gate,report["action_receipt"])
    print(json.dumps(report,sort_keys=True))
