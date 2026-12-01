"""Fixed internal product transport for bounded capacity LAB deployments.

No CI entrypoint, target provisioning, caller-supplied host/command, or automatic
retry. Deployment must independently attest the network, installed images and
owned fixture before using this adapter. It does not grant production authority.
"""
import asyncio,http.client,json,os
from copy import deepcopy
from temporalio.api.enums.v1 import EventType
from temporalio.client import Client
from worker.v3_e17_activity import read_json
from worker.v3_autonomous_contract import (CAPACITY_PROFILE,CAPACITY_WORKFLOW,
    CAPACITY_ACTIVITY,validate_admission,validate_capacity_result,match,require)
from capacity_target_owner import CapacityOwner,CapacityOwnerSet,serve_capacity
from concurrent.futures import ThreadPoolExecutor
from enterprise_context import digest

ROLES=tuple("V3_CAPACITY_"+r+"_TOKEN" for r in ("ISSUER","CONSUMER","CONTEXT","READBACK","ACTIVITY"))

def deployment_roles(env):
    """Explicit role snapshot; validate before any I/O and avoid ambient discovery."""
    require(env.get("AIOPS_LAB_AUTONOMY_PROFILE")==CAPACITY_PROFILE)
    internal=env.get("AIOPS_INTERNAL_TOKEN")
    require(isinstance(internal,str) and 32<=len(internal)<=256
            and all(33<=ord(ch)<=126 for ch in internal))
    tokens=[env.get(k) for k in ROLES]
    require(all(match(v,r"[a-f0-9]{64}") for v in tokens) and len(set(tokens+[internal]))==6)
    return {**dict(zip(ROLES,tokens)),"AIOPS_INTERNAL_TOKEN":internal,
            "AIOPS_LAB_AUTONOMY_PROFILE":CAPACITY_PROFILE}

def readback_token(env):
    """Validate the least-privilege verifier separately from action admission.

    A full action deployment still needs all five distinct credentials. A
    dedicated readback container must not need any write credentials.
    """
    if any(key in env for key in ROLES if key!="V3_CAPACITY_READBACK_TOKEN"):
        return deployment_roles(env)["V3_CAPACITY_READBACK_TOKEN"]
    require(env.get("AIOPS_LAB_AUTONOMY_PROFILE") in (None,CAPACITY_PROFILE))
    internal=env.get("AIOPS_INTERNAL_TOKEN")
    token=env.get("V3_CAPACITY_READBACK_TOKEN")
    require(isinstance(internal,str) and 32<=len(internal)<=256
            and all(33<=ord(ch)<=126 for ch in internal))
    require(match(token,r"[a-f0-9]{64}") and token!=internal)
    return token

def policy_readback(ident,*,env):
    token=readback_token(env)
    require(match(ident,r"LAB-[a-f0-9]{32}"))
    return read_json("policy",813,"GET","/internal/capacity/admissions/"+ident,token)

def activity_event_chain(events):
    """Validate completed activity event links, not a caller verdict.

    Temporal history binds execution and payloads; its identity string is not
    a cryptographic attestation of the host or causal proof.
    """
    types = (
        EventType.EVENT_TYPE_WORKFLOW_EXECUTION_STARTED,
        EventType.EVENT_TYPE_ACTIVITY_TASK_SCHEDULED,
        EventType.EVENT_TYPE_ACTIVITY_TASK_STARTED,
        EventType.EVENT_TYPE_ACTIVITY_TASK_COMPLETED,
        EventType.EVENT_TYPE_WORKFLOW_EXECUTION_COMPLETED,
    )
    selected = [[e for e in events if e.event_type == kind] for kind in types]
    require(all(len(group) == 1 for group in selected))
    start, scheduled, started, completed, terminal = [group[0] for group in selected]
    ids = [e.event_id for e in (start, scheduled, started, completed, terminal)]
    require(all(type(i) is int and i > 0 for i in ids) and ids == sorted(set(ids)))
    require(terminal.event_id == events[-1].event_id)
    all_ids = [e.event_id for e in events]
    require(all_ids == list(range(1, len(events) + 1)))
    s = started.activity_task_started_event_attributes
    c = completed.activity_task_completed_event_attributes
    require(s.scheduled_event_id == c.scheduled_event_id == scheduled.event_id
            and c.started_event_id == started.event_id and s.attempt == 1)
    forbidden = {EventType.EVENT_TYPE_ACTIVITY_TASK_FAILED,
                 EventType.EVENT_TYPE_ACTIVITY_TASK_TIMED_OUT,
                 EventType.EVENT_TYPE_ACTIVITY_TASK_CANCELED,
                 EventType.EVENT_TYPE_ACTIVITY_TASK_CANCEL_REQUESTED}
    require(not any(e.event_type in forbidden for e in events))
    return dict(zip(('workflow_started','activity_scheduled','activity_started',
                     'activity_completed','workflow_completed'), ids))


TIMING_NAMES=("workflow_started","activity_scheduled","activity_started",
              "activity_completed","workflow_completed")


def event_timing(events,chain):
    """Server event times in decimal epoch nanoseconds, not client wall clock."""
    require(set(chain)==set(TIMING_NAMES))
    values=[]
    for name in TIMING_NAMES:
        event=events[chain[name]-1]
        stamp=event.event_time
        require(event.event_id==chain[name] and type(stamp.seconds) is int
                and stamp.seconds>0 and type(stamp.nanos) is int and 0<=stamp.nanos<1_000_000_000)
        values.append(stamp.seconds*1_000_000_000+stamp.nanos)
    require(values==sorted(values))
    return dict(zip(TIMING_NAMES,map(str,values)))


def summarize_overlap(rows):
    """Measure common and pairwise server-history intervals; zero is valid."""
    from itertools import combinations
    require(type(rows) is list and 2<=len(rows)<=8)
    ordered=sorted(rows,key=lambda row:row["run_id"])
    require(len({row["run_id"] for row in ordered})==len(rows))
    clocks=[]
    for row in ordered:
        require(set(row)=={"run_id","receipt_sha256","history_sha256","event_time_ns"}
                and match(row["run_id"],r"RUN-[A-F0-9]{16}")
                and match(row["receipt_sha256"],r"[a-f0-9]{64}")
                and match(row["history_sha256"],r"[a-f0-9]{64}"))
        times=row["event_time_ns"]
        require(type(times) is dict and set(times)==set(TIMING_NAMES)
                and all(match(times[name],r"[1-9][0-9]{9,21}") for name in TIMING_NAMES))
        vals=[int(times[name]) for name in TIMING_NAMES]
        require(vals==sorted(vals))
        clocks.append(dict(zip(TIMING_NAMES,vals)))
    def overlap(group,start,end):
        return max(0,min(row[end] for row in group)-max(row[start] for row in group))
    def metrics(start,end):
        return {"all_overlap_ns":overlap(clocks,start,end),
                "overlapping_pairs":sum(overlap(pair,start,end)>0 for pair in combinations(clocks,2)),
                "possible_pairs":len(clocks)*(len(clocks)-1)//2}
    return {"classification":"TEMPORAL_SERVER_HISTORY_INTERVALS","runs":deepcopy(ordered),
            "workflow":metrics("workflow_started","workflow_completed"),
            "activity":metrics("activity_started","activity_completed"),
            "worker_identity_attested":False,"production_authorized":False}


async def collect(rid,args,*,with_timing=False):
    require(match(rid,r"RUN-[A-F0-9]{16}"));validate_admission(args)
    client=await asyncio.wait_for(Client.connect("temporal:7233"),timeout=5)
    handle=client.get_workflow_handle(rid)
    receipt=await asyncio.wait_for(handle.result(),timeout=50)
    history=await asyncio.wait_for(handle.fetch_history(),timeout=5)
    chain=activity_event_chain(history.events)
    starts=[e.workflow_execution_started_event_attributes for e in history.events if e.event_type==EventType.EVENT_TYPE_WORKFLOW_EXECUTION_STARTED]
    scheduled=[e.activity_task_scheduled_event_attributes for e in history.events if e.event_type==EventType.EVENT_TYPE_ACTIVITY_TASK_SCHEDULED]
    started=[e.activity_task_started_event_attributes for e in history.events if e.event_type==EventType.EVENT_TYPE_ACTIVITY_TASK_STARTED]
    completed=[e.activity_task_completed_event_attributes for e in history.events if e.event_type==EventType.EVENT_TYPE_ACTIVITY_TASK_COMPLETED]
    terminal=[e.workflow_execution_completed_event_attributes for e in history.events if e.event_type==EventType.EVENT_TYPE_WORKFLOW_EXECUTION_COMPLETED]
    require(history.workflow_id==rid and len(starts)==len(scheduled)==len(started)==len(completed)==len(terminal)==1)
    require(starts[0].workflow_type.name==CAPACITY_WORKFLOW and scheduled[0].activity_type.name==CAPACITY_ACTIVITY)
    require(scheduled[0].retry_policy.maximum_attempts==started[0].attempt==1)
    require(await client.data_converter.decode(starts[0].input.payloads)==[args])
    require(await client.data_converter.decode(scheduled[0].input.payloads)==[args])
    require(await client.data_converter.decode(completed[0].result.payloads)==[receipt])
    require(await client.data_converter.decode(terminal[0].result.payloads)==[receipt])
    proof={"workflow_id":rid,"workflow_type":CAPACITY_WORKFLOW,"activity_type":CAPACITY_ACTIVITY,
        "attempt":1,"history_events":len(history.events),"receipt_sha256":digest(receipt),
        "activity_event_chain":chain,"worker_history_bound":True,"worker_identity_attested":False}
    # Keep canonical historical proof unchanged for existing Learn and Verify.
    if with_timing:return receipt,proof,event_timing(history.events,chain)
    return receipt,proof


def measure_batch_overlap(cases,root):
    """Read completed histories and exact owner receipts, without submission."""
    from worker.v3_autonomous_contract import FIELDS
    require(type(cases) is list and 2<=len(cases)<=8)
    require(len({c["original_run_id"] for c in cases})==len(cases))
    async def read(case):
        ident=case["receipt_id"];rid=case["original_run_id"]
        require(match(ident,r"ACT-[a-f0-9]{32}") and match(rid,r"RUN-[A-F0-9]{16}"))
        saved=json.loads((root/(ident+".json")).read_text())
        require(saved["receipt_id"]==ident and digest(saved)==case["receipt_sha256"])
        receipt,proof,timing=await collect(rid,{k:saved[k] for k in FIELDS},with_timing=True)
        require(receipt==saved and digest(proof)==digest(case["temporal"]))
        return {"run_id":rid,"receipt_sha256":digest(receipt),"history_sha256":digest(proof),"event_time_ns":timing}
    async def all_rows():
        return await asyncio.gather(*(read(case) for case in cases))
    return summarize_overlap(asyncio.run(all_rows()))

def _prepare_action(target,a,read_run,root,*,load_verified,roles):
    require(callable(load_verified) and callable(read_run))
    a=deepcopy(a)
    p=a["plan"];rid=p["run_id"];review=p["review_id"]
    require(p["state"]=="PROPOSED" and type(p["max_attempts"]) is int and p["max_attempts"]==1)
    require(p["production_authorized"] is False and p["action_authorized"] is False and p["operational_decision"]=="DENY")
    require(load_verified(review)==a)
    owner=CapacityOwner(target=target,review_id=review,run_id=rid,context_sha256=p["target_context_sha256"],
        load_verified=load_verified,read_run=read_run,receipt_root=root,env=roles)
    return owner,a


def _execute_action(owner,a,roles):
    p=a["plan"];rid=p["run_id"];review=p["review_id"]
    grant=read_json("policy",813,"POST","/internal/capacity/issue",roles["V3_CAPACITY_ISSUER_TOKEN"],{"review_id":review})
    args={**grant,"review_id":review,"plan_sha256":a["plan_sha256"]}
    validate_admission(args)
    submitted=read_json("worker",815,"POST","/api/v3/lab/capacity/autonomous-start/"+rid,roles["AIOPS_INTERNAL_TOKEN"],args)
    require(submitted["workflow_id"]==rid and submitted["executor"]=="temporal" and submitted["production_authorized"] is False)
    receipt,proof=asyncio.run(collect(rid,args))
    validate_capacity_result(receipt,owner.read_run(),args,policy_readback(args["admission_id"],env=roles))
    require(json.loads((owner.root/(receipt["receipt_id"]+".json")).read_text())==receipt)
    return receipt,proof


def run_action(target,a,read_run,root,*,load_verified,env):
    roles=deployment_roles(env)
    owner,plan=_prepare_action(target,a,read_run,root,load_verified=load_verified,roles=roles)
    with serve_capacity(owner):
        return _execute_action(owner,plan,roles)


class BatchActionError(RuntimeError):
    """No automatic replay: an unconfirmed outcome requires independent readback."""
    def __init__(self,outcomes):
        super().__init__("capacity batch has unconfirmed outcomes; do not retry")
        self.outcomes=outcomes


def run_actions(items,root,*,env):
    """Internal bounded dispatch on one owned service, not an admission bypass.

    Each item is (target, proposal, canonical_run_reader, verified_plan_loader).
    All routes are validated before any issuance. All started tasks settle before
    owner teardown. Never retry even if one outcome becomes unconfirmed.
    """
    roles=deployment_roles(env)
    require(type(items) in (tuple,list) and 2<=len(items)<=8
            and all(type(item) is tuple and len(item)==4 for item in items))
    prepared=tuple(_prepare_action(target,a,reader,root,load_verified=loader,roles=roles)
                   for target,a,reader,loader in items)
    routes=CapacityOwnerSet(tuple(owner for owner,_ in prepared))
    results=[];outcomes=[]
    with serve_capacity(routes),ThreadPoolExecutor(max_workers=len(prepared)) as pool:
        futures=[pool.submit(_execute_action,owner,a,roles) for owner,a in prepared]
        for (owner,_),future in zip(prepared,futures):
            try:
                results.append(future.result())
                outcomes.append({"run_id":owner.run_id,"state":"COMPLETED"})
            except Exception:
                results.append(None)
                outcomes.append({"run_id":owner.run_id,"state":"UNCONFIRMED"})
    if any(result is None for result in results):
        raise BatchActionError(outcomes)
    return results


def prove_policy_denial(target,a,read_run,root,*,load_verified,env):
    """Actual authenticated product refusal, not just local evaluation.

    Require successful context delivery of the exact negative proposal:
    a disconnected owner or malformed response cannot count as this test.
    """
    roles=deployment_roles(env)
    require(callable(load_verified) and callable(read_run))
    p=a["plan"];review=p["review_id"];rid=p["run_id"];served=[]
    require(p["state"]=="ESCALATE" and p["lab_action"] is None)
    class ObservedOwner(CapacityOwner):
        def input(self,ident):
            result=super().input(ident)
            served.append(digest(result))
            return result
    owner=ObservedOwner(target=target,review_id=review,run_id=rid,context_sha256=p["target_context_sha256"],
        load_verified=load_verified,read_run=read_run,receipt_root=root,env=roles)
    before=sorted(p.name for p in root.glob("ACT-*.json"))
    with serve_capacity(owner):
        conn=http.client.HTTPConnection("policy",813,timeout=10)
        try:
            conn.request("POST","/internal/capacity/issue",body=json.dumps({"review_id":review}),
                headers={"Authorization":"Bearer "+roles["V3_CAPACITY_ISSUER_TOKEN"],"Content-Type":"application/json"})
            res=conn.getresponse();raw=res.read(4097)
            require(len(raw)<=4096)
            body=json.loads(raw)
            require(res.status==409 and body=={"operational_decision":"DENY","production_authorized":False})
        finally:conn.close()
    require(served==[digest(a)])
    require(target.attempts==0 and before==sorted(p.name for p in root.glob("ACT-*.json")))
    return {"http_status":409,"response":body,"verified_context_sha256":served[0],"admission_granted":False,
        "action_receipts_unchanged":True,"production_authorized":False}

