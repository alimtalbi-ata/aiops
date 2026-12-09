"""Native Temporal UI test fixture. No AIOPS action, Core, HITL, or ticket."""
import asyncio
from datetime import timedelta
import json
from pathlib import Path
import uuid
from temporalio import activity, workflow
from temporalio.client import Client
from temporalio.common import RetryPolicy
from temporalio.worker import Worker

QUEUE="e17-temporal-ui-fixture-only"


@activity.defn(name="v3_e17_reset_lab_http_delay")
async def harmless_fixture():
    # The wire type matches the E17 browser filter only. No target is touched.
    return {"classification":"TEMPORAL_UI_FIXTURE_ONLY","production_authorized":False}


@workflow.defn(name="E17ProductRecoveryWorkflow",sandboxed=False)
class BrowserFixture:
    @workflow.run
    async def run(self):
        return await workflow.execute_activity(harmless_fixture,
                    start_to_close_timeout=timedelta(seconds=10),
                    retry_policy=RetryPolicy(maximum_attempts=1))


async def main():
    source=Path("/lab/source-sha").read_text().strip()
    rid="RUN-"+uuid.uuid4().hex[:16].upper()
    other="RUN-"+uuid.uuid4().hex[:16].upper()
    assert rid!=other
    client=await asyncio.wait_for(Client.connect("temporal:7233"),timeout=10)
    async with Worker(client,task_queue=QUEUE,workflows=[BrowserFixture],activities=[harmless_fixture]):
        handle=await client.start_workflow(BrowserFixture.run,id=rid,task_queue=QUEUE,
                                           execution_timeout=timedelta(seconds=45))
        result=await asyncio.wait_for(handle.result(),timeout=30)
        assert result=={"classification":"TEMPORAL_UI_FIXTURE_ONLY","production_authorized":False}
        history=await asyncio.wait_for(handle.fetch_history(),timeout=10)
    assert history.workflow_id==rid and 5<=len(history.events)<=64
    rows=[]
    for e in history.events:
        enum=e.DESCRIPTOR.fields_by_name["event_type"].enum_type
        rows.append({"event_id":e.event_id,"event_type":enum.values_by_number[e.event_type].name,
                     "event_time_utc":e.event_time.ToJsonString()})
    assert rows[-1]["event_type"]=="EVENT_TYPE_WORKFLOW_EXECUTION_COMPLETED"
    assert sum(e["event_type"]=="EVENT_TYPE_ACTIVITY_TASK_COMPLETED" for e in rows)==1
    print(json.dumps({"classification":"TEMPORAL_UI_FIXTURE_ONLY","source_sha":source,
          "console":"temporal","run_id":rid,"comparison_run_id":other,"production_authorized":False,
          "temporal":{"temporal_run_id":history.events[0].workflow_execution_started_event_attributes.original_execution_run_id,
                      "events":rows}},sort_keys=True))


if __name__=="__main__":
    asyncio.run(main())
