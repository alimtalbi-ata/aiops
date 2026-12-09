"""Independent SDK read from the pinned running Worker; read-only, no execution."""
import asyncio
import hashlib
import json
import re
import sys
from temporalio.client import Client
from temporalio.api.enums.v1 import EventType


def require(ok,reason):
    if not ok:
        raise ValueError(reason)


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":"),
                                     allow_nan=False).encode()).hexdigest()


async def read_history(rid,receipt_id,receipt_sha,action_sha,count):
    require(re.fullmatch(r"RUN-[A-F0-9]{16}",rid)
            and re.fullmatch(r"HITL-[a-f0-9]{32}",receipt_id)
            and all(re.fullmatch(r"[a-f0-9]{64}",v) for v in (receipt_sha,action_sha))
            and 5<=int(count)<=64,"invalid proof pins")
    client=await asyncio.wait_for(Client.connect("temporal:7233"),timeout=5)
    history=await asyncio.wait_for(client.get_workflow_handle(rid).fetch_history(),timeout=10)
    events=history.events
    require(history.workflow_id==rid and len(events)==int(count),"history mismatch")
    def one(kind):
        rows=[e for e in events if e.event_type==kind]
        require(len(rows)==1,"event cardinality mismatch")
        return rows[0]
    start=one(EventType.EVENT_TYPE_WORKFLOW_EXECUTION_STARTED)
    scheduled=one(EventType.EVENT_TYPE_ACTIVITY_TASK_SCHEDULED)
    started=one(EventType.EVENT_TYPE_ACTIVITY_TASK_STARTED)
    completed=one(EventType.EVENT_TYPE_ACTIVITY_TASK_COMPLETED)
    terminal=one(EventType.EVENT_TYPE_WORKFLOW_EXECUTION_COMPLETED)
    s=start.workflow_execution_started_event_attributes
    a=scheduled.activity_task_scheduled_event_attributes
    w=started.activity_task_started_event_attributes
    c=completed.activity_task_completed_event_attributes
    t=terminal.workflow_execution_completed_event_attributes
    native_id=s.original_execution_run_id
    require(re.fullmatch(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}",native_id)
            and s.workflow_type.name=="E17ProductRecoveryWorkflow"
            and s.task_queue.name==a.task_queue.name=="aiops-v3-boundary"
            and a.activity_type.name=="v3_e17_reset_lab_http_delay"
            and a.retry_policy.maximum_attempts==w.attempt==1
            and re.fullmatch(r"aiops-v3-[a-f0-9]{32}",w.identity)
            and w.scheduled_event_id==c.scheduled_event_id==scheduled.event_id
            and c.started_event_id==started.event_id and terminal.event_id==events[-1].event_id,
            "native execution linkage mismatch")
    # Explicit native execution identity, not merely a reusable workflow name.
    exact=await asyncio.wait_for(client.get_workflow_handle(rid,run_id=native_id).fetch_history(),timeout=10)
    require(exact.events==events,"native execution changed")
    approval={"receipt_id":receipt_id,"receipt_sha256":receipt_sha}
    require(await client.data_converter.decode(s.input.payloads)==[approval]
            and await client.data_converter.decode(a.input.payloads)==[approval],"approval mismatch")
    result=await client.data_converter.decode(c.result.payloads)
    require(len(result)==1 and result==await client.data_converter.decode(t.result.payloads)
            and digest(result[0])==action_sha,"native action receipt mismatch")
    rows=[]
    for e in events:
        enum=e.DESCRIPTOR.fields_by_name["event_type"].enum_type
        rows.append({"event_id":e.event_id,"event_type":enum.values_by_number[e.event_type].name,
                     "event_time_utc":e.event_time.ToJsonString()})
    require([e["event_id"] for e in rows]==list(range(1,len(rows)+1)),"event sequence mismatch")
    return {"classification":"V3_E17_TEMPORAL_NATIVE_READBACK","workflow_id":rid,
        "temporal_run_id":native_id,"workflow_type":s.workflow_type.name,"activity_type":a.activity_type.name,
        "activity_attempt":w.attempt,"history_events":len(rows),"events":rows,
        "event_projection_sha256":digest(rows),"action_receipt_sha256":action_sha,
        "raw_payload_exported":False,"production_authorized":False}


if __name__=="__main__":
    print(json.dumps(asyncio.run(read_history(*sys.argv[1:])),sort_keys=True))
