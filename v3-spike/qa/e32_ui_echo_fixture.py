"""One harmless Temporal workflow carrying a synthetic marker; no app action."""
import asyncio
from datetime import timedelta
import json
from pathlib import Path
import re
import sys
import uuid

from temporalio import activity
from temporalio.client import Client
from temporalio.common import WorkflowIDReusePolicy
from temporalio.service import RPCError, RPCStatusCode
from temporalio.worker import Worker

from dependency_cache_temporal_readback import read_completed_temporal
from dependency_component_archive import digest, require
from e32_ui_echo_workflow import Echo

MARKER={"scope":"TEMPORAL_UI_ECHO_WITH_NO_PRODUCT_ACTION"}
QUEUE="e32-ui-echo-disposable"


@activity.defn(name="v3_dependency_autonomous_restore")
async def echo():
    return MARKER


async def wait_for_namespace(client):
    # Namespace describe can succeed before the server's execution/visibility
    # path sees it. Poll that read path before the only workflow submission.
    deadline=asyncio.get_running_loop().time()+45
    while True:
        try:
            async for _ in client.list_workflows(page_size=1,rpc_timeout=timedelta(seconds=3)):
                break
            return
        except RPCError as exc:
            if exc.status != RPCStatusCode.NOT_FOUND:
                raise
            if asyncio.get_running_loop().time()>=deadline:
                raise RuntimeError("ECHO_NAMESPACE_NOT_READY") from None
        await asyncio.sleep(1)


async def main():
    source=sys.argv[1]
    require(re.fullmatch(r"[a-f0-9]{40}",source) is not None
            and Path("/lab/source-sha").read_text().strip()==source,"foreign QA browser image")
    rid="RUN-"+uuid.uuid4().hex[:16].upper()
    client=await asyncio.wait_for(Client.connect("temporal:7233"),timeout=10)
    await asyncio.wait_for(wait_for_namespace(client),timeout=50)
    # This isolated namespace has no Core, Policy or product Worker.
    async with Worker(client,task_queue=QUEUE,workflows=[Echo],activities=[echo]):
        h=await client.start_workflow(Echo.run,id=rid,task_queue=QUEUE,
            id_reuse_policy=WorkflowIDReusePolicy.REJECT_DUPLICATE,
            execution_timeout=timedelta(seconds=30))
        pin=h.result_run_id
        require(await h.result(follow_runs=False)==MARKER,"changed fixture marker")
    result,proof=await read_completed_temporal(client,rid,pin,digest(MARKER))
    require(result==MARKER,"changed native result")
    hist=await asyncio.wait_for(client.get_workflow_handle(rid,run_id=pin).fetch_history(),timeout=10)
    events=[]
    for e in hist.events:
        enum=e.DESCRIPTOR.fields_by_name["event_type"].enum_type
        events.append({"event_id":e.event_id,"event_type":enum.values_by_number[e.event_type].name})
    print(json.dumps({"source_sha":source,"run_id":rid,"temporal_run_id":pin,"history":proof,
                      "events":events,"fixture_only":True},sort_keys=True))


if __name__=="__main__":
    asyncio.run(main())
