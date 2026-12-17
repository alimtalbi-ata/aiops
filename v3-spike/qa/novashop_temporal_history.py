"""Standalone reader sent to the installed Worker via docker exec."""
import asyncio
import hashlib
import json
import re
import sys

from temporalio.client import Client


def validate(events):
    names = ("workflow_execution_started", "activity_task_scheduled",
             "activity_task_started", "activity_task_completed", "workflow_execution_completed")
    selected = {}
    for name in names:
        found = [e for e in events if e.HasField(name + "_event_attributes")]
        if len(found) != 1:
            raise ValueError("unexpected history")
        selected[name] = found[0]
    start, sched, started, completed, end = selected.values()
    ws = start.workflow_execution_started_event_attributes
    sa = sched.activity_task_scheduled_event_attributes
    aa = started.activity_task_started_event_attributes
    ca = completed.activity_task_completed_event_attributes
    we = end.workflow_execution_completed_event_attributes
    if not (ws.workflow_type.name == "NovaShopS3RecoveryWorkflow"
            and sa.activity_type.name == "v3_novashop_s3_restore"
            and sa.retry_policy.maximum_attempts == aa.attempt == 1
            and aa.scheduled_event_id == ca.scheduled_event_id == sched.event_id
            and ca.started_event_id == started.event_id
            and 0 < start.event_id < sched.event_id < started.event_id < completed.event_id < end.event_id):
        raise ValueError("foreign history")
    # The boundary uses the same random identity for Client and Worker.
    # This proves consistency of server records, not hardware identity.
    if not (re.fullmatch(r"aiops-v3-[0-9a-f]{32}", ws.identity)
            and ws.identity == aa.identity == ca.identity
            and ws.task_queue.name == sa.task_queue.name == "aiops-v3-boundary"):
        raise ValueError("foreign worker")
    # NovaShop forwards one admission and returns the activity receipt unchanged.
    if not (len(ws.input.payloads) == len(ca.result.payloads) == 1
            and ws.input == sa.input and ca.result == we.result):
        raise ValueError("unbound activity payload")
    return selected


async def read_history(client, rid):
    handle = client.get_workflow_handle(rid)
    result = await asyncio.wait_for(handle.result(), timeout=26)
    history = await asyncio.wait_for(handle.fetch_history(), timeout=5)
    events = history.events
    if not 0 < len(events) <= 100:
        raise ValueError("history bound")
    selected = validate(events)
    activity = selected["activity_task_started"].activity_task_started_event_attributes
    schedule = selected["activity_task_scheduled"].activity_task_scheduled_event_attributes
    final = selected["workflow_execution_completed"].workflow_execution_completed_event_attributes
    if await client.data_converter.decode(final.result.payloads) != [result]:
        raise ValueError("workflow result changed")
    encoded = [e.SerializeToString(deterministic=True).hex() for e in events]
    if sum(map(len, encoded)) > 4194304:
        raise ValueError("history bound")
    raw = json.dumps(encoded, sort_keys=True, separators=(",", ":")).encode()
    return {
        "classification": "NOVASHOP_TEMPORAL_SERVER_HISTORY", "workflow_id": rid,
        "activity_attempt": activity.attempt, "maximum_attempts": schedule.retry_policy.maximum_attempts, "history_event_count": len(events),
        "history_sha256": hashlib.sha256(raw).hexdigest(), "event_ids": {k: v.event_id for k, v in selected.items()},
        "result": result, "production_authorized": False,
    }


async def main():
    client = await Client.connect("temporal:7233")
    print(json.dumps(await read_history(client, sys.argv[1]), separators=(",", ":")))


if __name__ == "__main__":
    asyncio.run(main())
