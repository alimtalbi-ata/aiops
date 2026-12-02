"""Dedicated internal capacity target adapter, not a public provisioning API.

The deployment owns a bounded inventory of fixtures, verified proposal loaders, and canonical Core
reader. HTTP callers may only request that existing proposal or submit the exact
scheduled admission. No caller-supplied command, path, host or fixture creation.
"""
import asyncio,hmac,json,os,re,stat
from copy import deepcopy
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from contextlib import contextmanager
import threading
from worker.v3_autonomous_contract import (CAPACITY_PROFILE,CAPACITY_WORKFLOW,CAPACITY_ACTIVITY,
    CAPACITY_SCOPES,validate_admission,match,require)
from enterprise_context import digest

INPUT="/internal/capacity/admission-input"
RESTORE="/internal/capacity/restore"

async def verify_scheduled(rid,args):
    from temporalio.api.enums.v1 import EventType
    from temporalio.client import Client
    client=await asyncio.wait_for(Client.connect("temporal:7233"),timeout=5)
    history=await asyncio.wait_for(client.get_workflow_handle(rid).fetch_history(),timeout=5)
    starts=[e.workflow_execution_started_event_attributes for e in history.events
            if e.event_type==EventType.EVENT_TYPE_WORKFLOW_EXECUTION_STARTED]
    scheduled=[e.activity_task_scheduled_event_attributes for e in history.events
            if e.event_type==EventType.EVENT_TYPE_ACTIVITY_TASK_SCHEDULED]
    require(history.workflow_id==rid and 1<=len(history.events)<=64 and len(starts)==len(scheduled)==1)
    start,action=starts[0],scheduled[0]
    require(start.workflow_type.name==CAPACITY_WORKFLOW and start.task_queue.name=="aiops-v3-boundary"
        and action.activity_type.name==CAPACITY_ACTIVITY and action.task_queue.name=="aiops-v3-boundary"
        and action.retry_policy.maximum_attempts==1)
    require(await client.data_converter.decode(start.input.payloads)==[args]
        and await client.data_converter.decode(action.input.payloads)==[args])
    terminal={EventType.EVENT_TYPE_ACTIVITY_TASK_COMPLETED,EventType.EVENT_TYPE_ACTIVITY_TASK_FAILED,
        EventType.EVENT_TYPE_ACTIVITY_TASK_TIMED_OUT,EventType.EVENT_TYPE_ACTIVITY_TASK_CANCELED,
        EventType.EVENT_TYPE_WORKFLOW_EXECUTION_COMPLETED,EventType.EVENT_TYPE_WORKFLOW_EXECUTION_FAILED,
        EventType.EVENT_TYPE_WORKFLOW_EXECUTION_TIMED_OUT,EventType.EVENT_TYPE_WORKFLOW_EXECUTION_CANCELED,
        EventType.EVENT_TYPE_WORKFLOW_EXECUTION_TERMINATED}
    require(not any(e.event_type in terminal for e in history.events))

def scheduled(rid,args):
    asyncio.run(verify_scheduled(rid,args))

class CapacityOwner:
    def __init__(self,*,target,review_id,run_id,context_sha256,load_verified,read_run,
                 receipt_root,env=None,verify=scheduled,consume=None):
        env=os.environ if env is None else env
        self.context_token=env.get("V3_CAPACITY_CONTEXT_TOKEN","")
        self.activity_token=env.get("V3_CAPACITY_ACTIVITY_TOKEN","")
        self.consumer_token=env.get("V3_CAPACITY_CONSUMER_TOKEN","")
        internal=env.get("AIOPS_INTERNAL_TOKEN","")
        tokens=(self.context_token,self.activity_token,self.consumer_token)
        require(env.get("AIOPS_LAB_AUTONOMY_PROFILE")==CAPACITY_PROFILE
            and all(match(t,r"[a-f0-9]{64}") for t in tokens) and len(set(tokens+(internal,)))==4
            and isinstance(internal,str) and 32<=len(internal)<=256
            and all(33<=ord(ch)<=126 for ch in internal))
        require(match(review_id,r"AI-[a-f0-9]{32}") and match(run_id,r"RUN-[A-F0-9]{16}")
            and match(context_sha256,r"[a-f0-9]{64}") and target.state=="FAULT")
        self.target=target;self.review_id=review_id;self.run_id=run_id;self.context_sha256=context_sha256
        self.load_verified=load_verified;self.read_run=read_run;self.verify=verify
        self.consume=consume or self._consume
        self.root=Path(receipt_root)
        info=self.root.lstat()
        require(self.root.is_absolute() and self.root.resolve()==self.root and stat.S_ISDIR(info.st_mode)
            and info.st_uid==os.getuid() and not info.st_mode&0o077)

    def _consume(self,ident,sha,rid):
        from worker.v3_e17_activity import read_json
        return read_json("policy",813,"POST","/internal/capacity/consume",self.consumer_token,
            {"admission_id":ident,"admission_sha256":sha,"workflow_id":rid})

    def input(self,review_id):
        require(review_id==self.review_id and self.target.state=="FAULT")
        data=deepcopy(self.load_verified(review_id));p=data["plan"];o=data["observation"]
        action,resource=CAPACITY_SCOPES[self.target.kind]
        require(data["review_id"]==review_id and p["review_id"]==review_id
            and p["run_id"]==self.run_id and p["target_context_sha256"]==self.context_sha256
            and p["incident_type"]==self.target.kind and digest(p)==data["plan_sha256"]
            and o["target_id"]==self.target.target_id and o["resource"]==resource
            and o["probe"]==self.target.probe())
        # Read-only context may expose an explicit refusal to Policy. This is
        # not a grant and restore must independently require PROPOSED.
        if p["state"]=="ESCALATE":
            require(data["decision"]=="ESCALATE" and p["lab_action"] is None and type(p["max_attempts"]) is int and p["max_attempts"]==0
                and p["action_authorized"] is False and p["production_authorized"] is False
                and p["operational_decision"]=="DENY" and data["action_authorized"] is False
                and data["production_authorized"] is False and data["operational_decision"]=="DENY")
            return data
        require(p["state"]=="PROPOSED" and p["lab_action"]=={"target_id":self.target.target_id,"action":action,"resource":resource})
        if "fresh_observation" in data:
            from policy.lab_autonomy import check_capacity_refresh
            from datetime import datetime,timezone
            check_capacity_refresh(data,datetime.now(timezone.utc))
        return data

    def restore(self,args):
        require(type(args) is dict and args.get("workflow_id")==self.run_id)
        admission={k:v for k,v in args.items() if k!="workflow_id"}
        validate_admission(admission)
        require(admission["review_id"]==self.review_id)
        # Read proposal without a lock spanning the Policy callback: Policy
        # independently reloads this same owner via admission-input.
        current=self.input(self.review_id)
        require(current["plan"]["state"]=="PROPOSED" and current["plan_sha256"]==admission["plan_sha256"])
        self.verify(self.run_id,admission)
        result=self.target.apply_consumed_admission(args=admission,read_run=self.read_run,
            consume_verified=self.consume,context_sha256=self.context_sha256)
        path=self.root/(result["receipt_id"]+".json")
        fd=os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW,0o600)
        with os.fdopen(fd,"w") as stream:
            json.dump(result,stream,sort_keys=True,separators=(",",":"),allow_nan=False)
            stream.flush();os.fsync(stream.fileno())
        dfd=os.open(self.root,os.O_RDONLY|os.O_DIRECTORY)
        try:os.fsync(dfd)
        finally:os.close(dfd)
        require(json.loads(path.read_text())==result)
        return result

class CapacityOwnerSet:
    """Static deployment-owned routes, never caller-provisioned targets."""
    def __init__(self, owners):
        require(type(owners) in (tuple,list) and 1<=len(owners)<=8
                and all(isinstance(o,CapacityOwner) for o in owners))
        owners=tuple(owners)
        for key in ("review_id","run_id"):
            require(len({getattr(o,key) for o in owners})==len(owners))
        require(len({o.target.target_id for o in owners})==len(owners)
                and all(o.target.state=="FAULT" for o in owners))
        first=owners[0]
        require(all((o.context_token,o.activity_token,o.consumer_token,o.root)==
                    (first.context_token,first.activity_token,first.consumer_token,first.root) for o in owners))
        self.context_token=first.context_token
        self.activity_token=first.activity_token
        self._by_review={o.review_id:o for o in owners}
        self._by_run={o.run_id:o for o in owners}

    def input(self,args):
        require(type(args) is dict and set(args)=={"review_id"}
                and match(args["review_id"],r"AI-[a-f0-9]{32}"))
        owner=self._by_review.get(args["review_id"])
        require(owner is not None)
        return owner.input(args["review_id"])

    def restore(self,args):
        require(type(args) is dict and match(args.get("workflow_id"),r"RUN-[A-F0-9]{16}")
                and match(args.get("review_id"),r"AI-[a-f0-9]{32}"))
        owner=self._by_run.get(args["workflow_id"])
        require(owner is not None and owner is self._by_review.get(args["review_id"]))
        return owner.restore(args)


class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def reply(self,status,data):
        raw=json.dumps(data,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
        self.send_response(status);self.send_header("Content-Type","application/json")
        self.send_header("Content-Length",str(len(raw)));self.end_headers();self.wfile.write(raw)
    def do_POST(self):
        deny={"operational_decision":"DENY","production_authorized":False}
        owner=self.server.owner
        if self.path not in (INPUT,RESTORE):self.reply(404,deny);return
        token=owner.context_token if self.path==INPUT else owner.activity_token
        if not hmac.compare_digest(self.headers.get("Authorization",""),"Bearer "+token):
            self.reply(401,deny);return
        try:
            if self.headers.get("Transfer-Encoding") or len(self.headers.get_all("Content-Length",[]))!=1:
                raise ValueError("invalid framing")
            length=int(self.headers["Content-Length"])
            if not 0<length<=4096:raise ValueError("invalid length")
            self.connection.settimeout(5)
            def pairs(items):
                data={}
                for k,v in items:
                    if k in data:raise ValueError("duplicate key")
                    data[k]=v
                return data
            args=json.loads(self.rfile.read(length),object_pairs_hook=pairs)
            if self.path==INPUT:
                result=owner.input(args)
            else:result=owner.restore(args)
            self.reply(200,result)
        except Exception:self.reply(409,deny)

@contextmanager
def serve_capacity(owner,address=("0.0.0.0",817)):
    """Internal service; only deployment code calls this context manager."""
    routes=CapacityOwnerSet((owner,)) if isinstance(owner,CapacityOwner) else owner
    require(isinstance(routes,CapacityOwnerSet))
    with ThreadingHTTPServer(address,Handler) as server:
        server.owner=routes
        thread=threading.Thread(target=server.serve_forever)
        thread.start()
        try:yield server
        finally:
            server.shutdown();thread.join(5)
            if thread.is_alive():raise RuntimeError("capacity server leaked")
