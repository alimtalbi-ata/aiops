"""Independently read one completed E33 disposable-fixture execution; no writes."""
from datetime import timedelta
import re

from temporalio.api.enums.v1 import EventType

from e33_verify_journal_readback import bind_from_journal
from lab_enterprise_component_proxies import digest
from n8n_e33_temporal import ACTION, VERIFY, WORKFLOW, require, task_queue, validate_args

PREFIX = "workflow_execution_"
START, END = PREFIX + "started", PREFIX + "completed"
ACTIVITY = ("activity_task_scheduled", "activity_task_started", "activity_task_completed")
TASK = frozenset(("workflow_task_scheduled", "workflow_task_started", "workflow_task_completed"))
SHAPE = (START, *ACTIVITY, *ACTIVITY, END)
UUID = r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}"


def attribute(event):
    field = event.WhichOneof("attributes")
    require(field is not None, "history event has no attributes")
    name = field.removesuffix("_event_attributes")
    require(EventType.Name(event.event_type) == "EVENT_TYPE_" + name.upper(),
            "history event type and attributes differ")
    return name


async def one(converter, payloads):
    require(len(payloads.payloads) == 1 and payloads.ByteSize() <= 65536,
            "one bounded history payload required")
    values = await converter.decode_wrapper(payloads)
    require(len(values) == 1, "one decoded history value required")
    return values[0]


async def read_exact_history(client, *, namespace, run_id, temporal_run_id, args):
    """Client/namespace/IDs must come from the trusted LAB owner, not a result."""
    queue = task_queue(run_id)
    validate_args(args)
    require(type(namespace) is str and bool(namespace) and client.namespace == namespace
            and type(temporal_run_id) is str and re.fullmatch(UUID, temporal_run_id)
            and temporal_run_id != "00000000-0000-0000-0000-000000000000",
            "exact Temporal scope required")
    handle = client.get_workflow_handle(run_id, run_id=temporal_run_id)
    events, kinds = [], []
    async for event in handle.fetch_history_events(skip_archival=True, page_size=64,
                                                   rpc_timeout=timedelta(seconds=5)):
        require(len(events) < 64 and event.event_id == len(events) + 1,
                "unexpected history size or discontinuity")
        events.append(event)
        kinds.append(attribute(event))
    require(bool(kinds) and kinds[0] == START and kinds[-1] == END, "terminal history required")
    chosen = [(kind, event) for kind, event in zip(kinds, events) if kind not in TASK]
    require(tuple(k for k, _ in chosen) == SHAPE, "unexpected event or activity order")
    start = getattr(chosen[0][1], START + "_event_attributes")
    end = getattr(chosen[-1][1], END + "_event_attributes")
    require(start.workflow_type.name == WORKFLOW and start.task_queue.name == queue
            and start.original_execution_run_id == temporal_run_id
            and start.first_execution_run_id == temporal_run_id and not start.continued_execution_run_id
            and start.attempt == 1 and not end.new_execution_run_id,
            "foreign, retried or continued workflow")
    converter = client.data_converter
    require(digest(await one(converter, start.input)) == digest(args), "foreign initial admission")
    values = []
    for i, (name, expected) in enumerate(((ACTION, args), (VERIFY, args["admission_id"]))):
        scheduled, started, completed = [e for _, e in chosen[1 + i * 3:4 + i * 3]]
        s, a, c = [getattr(e, key + "_event_attributes")
                   for e, key in zip((scheduled, started, completed), ACTIVITY)]
        require(s.activity_type.name == name and s.task_queue.name == queue
                and s.retry_policy.maximum_attempts == 1
                and a.attempt == 1 and a.scheduled_event_id == scheduled.event_id
                and c.scheduled_event_id == scheduled.event_id and c.started_event_id == started.event_id,
                "foreign, repeated or unlinked activity")
        require(digest(await one(converter, s.input)) == digest(expected), "foreign activity input")
        values.append(await one(converter, c.result))
    final = await one(converter, end.result)
    require(type(final) is dict and digest(final.get("effect")) == digest(values[0])
            and digest(final.get("readback")) == digest(values[1]),
            "terminal result differs from the two recorded activities")
    return final


async def read_verify_input(client, *, namespace, run_id, target_id, temporal_run_id, args, journal):
    final = await read_exact_history(client, namespace=namespace, run_id=run_id,
                                     temporal_run_id=temporal_run_id, args=args)
    return bind_from_journal(final, journal=journal, run_id=run_id, target_id=target_id,
                             admission_id=args["admission_id"], temporal_run_id=temporal_run_id)
