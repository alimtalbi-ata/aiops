"""Independent RPC witness test: a local SDK test server, no product or Worker."""
import ast,asyncio,json,threading,uuid,hashlib,sys
from pathlib import Path
from types import SimpleNamespace
from importlib.metadata import version
from temporalio.testing import WorkflowEnvironment
from temporalio.service import RPCError,RPCStatusCode

if len(sys.argv)!=2 or version("temporalio")!="1.17.0":
    raise SystemExit("use temporalio 1.17.0 and pass the patched smoke file")
p=Path(sys.argv[1])
raw=p.read_bytes()
if hashlib.sha256(raw).hexdigest()!="b4e4dc6eef47c9bc86ab4d2b853fee2611c8cf4785d6504108273d6a03762e37":
    raise SystemExit("apply the exact pending-only candidate patch; unexpected smoke file")
tree=ast.parse(raw)
helper=next(x for x in tree.body if getattr(x,"name",None)=="observe_pending_hitl")
exec(compile(ast.Module(body=[helper],type_ignores=[]),"<exact witness>","exec"))
key="RUN-CI-EPHEMERAL-"+uuid.uuid4().hex.upper()
inc="INC-CI-EPHEMERAL"
async def run():
    target=SimpleNamespace(_action_lock=threading.Lock(),_state="DEGRADED",delay=0.3,_result=None)
    def avail(rid):
        return dict(run_id=rid,incident_id=inc,state="AVAILABLE",operational_decision="DENY",production_authorized=False)
    def req(rid):
        return dict(run_id=rid,decision="HUMAN_APPROVAL",operational_decision="DENY",production_authorized=False)
    scoped=SimpleNamespace(availability=avail)
    async with await asyncio.wait_for(WorkflowEnvironment.start_time_skipping(), timeout=34) as env:
        client=env.client
        missing=await observe_pending_hitl(client,scoped,target,req(key),key,inc,0.3)
        if missing["temporal_describe_status"]!="NOT_FOUND": raise ValueError("unexpected not-found witness")
        found_key=key+"-EXISTS"
        handle=await client.start_workflow("INERT_UNPOLLED_LAB_MARKER",id=found_key,task_queue=key+"-NO-WORKERS")
        try:
            await observe_pending_hitl(client,scoped,target,req(found_key),found_key,inc,0.3)
        except ValueError as exc:
            if str(exc)!="HITL workflow exists before approval": raise
        else:
            raise RuntimeError("existing workflow accepted")
        state=(await handle.describe()).status.name
        if state!="RUNNING": raise RuntimeError("unexpected marker state")
        await handle.terminate(reason="cleanup isolated inert check")
    try:
        await observe_pending_hitl(client,scoped,target,req(key),key,inc,0.3)
    except RPCError as exc:
        if exc.status==RPCStatusCode.NOT_FOUND: raise
        down=exc.status.name
    except TimeoutError:
        down="TIMEOUT"
    else:
        raise RuntimeError("offline treated as missing")
    print(json.dumps({"result":"PASS","scope":"ISOLATED_TEMPORAL_RPC_ONLY","sdk":version("temporalio"),
        "missing_workflow":missing["temporal_describe_status"],"existing_workflow_rejected":True,
        "offline_rejected_as":down,"registered_workers":0,"business_activities":0,
        "other_inputs":"local stand-ins","source_sha256":hashlib.sha256(p.read_bytes()).hexdigest()},sort_keys=True))
asyncio.run(run())
