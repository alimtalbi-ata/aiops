"""Read an already completed E32 LAB workflow, without submission or follow-runs."""
import asyncio

from dependency_component_archive import digest, require
from worker.v3_autonomous_contract import match

def history_digest(history):
    # Complete ordered event bytes, without exporting potentially sensitive arguments.
    events=history.events
    require(0<len(events)<=100,"unexpected history size")
    encoded=[event.SerializeToString(deterministic=True).hex() for event in events]
    require(sum(map(len,encoded))<=4_194_304,"history exceeds archive bound")
    return digest(encoded)

def _proof(rid, history, receipt_sha256):
    event_fields=("workflow_execution_started","activity_task_scheduled","activity_task_started",
                  "activity_task_completed","workflow_execution_completed")
    events={}
    for name in event_fields:
        found=[e for e in history.events if e.HasField(name+"_event_attributes")]
        require(len(found)==1,"unexpected Temporal history")
        events[name]=found[0]
    start,scheduled,started,completed,finished=(events[n] for n in event_fields)
    sa=scheduled.activity_task_scheduled_event_attributes
    aa=started.activity_task_started_event_attributes
    ca=completed.activity_task_completed_event_attributes
    require(start.workflow_execution_started_event_attributes.workflow_type.name=="DependencyAutonomousRecoveryWorkflow"
            and sa.activity_type.name=="v3_dependency_autonomous_restore"
            and sa.retry_policy.maximum_attempts==1 and aa.attempt==1
            and aa.scheduled_event_id==scheduled.event_id
            and ca.scheduled_event_id==scheduled.event_id and ca.started_event_id==started.event_id,
            "foreign Temporal activity")
    proof={"classification":"E32_TEMPORAL_SERVER_HISTORY","workflow_id":rid,
           "history_event_count":len(history.events),
           "history_sha256":history_digest(history),
           "event_ids":{k:e.event_id for k,e in events.items()},
           "activity_attempt":aa.attempt,"receipt_sha256":receipt_sha256,
           "activity_links":{"scheduled_event_id":aa.scheduled_event_id,
               "completed_scheduled_event_id":ca.scheduled_event_id,
               "completed_started_event_id":ca.started_event_id,
               "maximum_attempts":sa.retry_policy.maximum_attempts,
               "workflow_type":start.workflow_execution_started_event_attributes.workflow_type.name,
               "activity_type":sa.activity_type.name},
           "production_authorized":False,"worker_identity_attested":False}
    return proof


def temporal_history_proof(rid, result, history):
    return _proof(rid, history, digest(result))


async def read_completed_temporal(client, rid, temporal_run_id, expected_action_sha256):
    """The trusted LAB caller pins the exact native execution and owner action hash.

    The client is already bound to the authenticated producer installation.
    It must not be built from user input. This path does not grant capabilities.
    """
    require(match(rid, r"RUN-[A-F0-9]{16}")
            and match(temporal_run_id, r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}")
            and match(expected_action_sha256, r"[a-f0-9]{64}"), "invalid Temporal readback identity")
    handle = client.get_workflow_handle(rid, run_id=temporal_run_id)
    history = await asyncio.wait_for(handle.fetch_history(), timeout=10)
    verify_execution(history, rid, temporal_run_id)
    # The existing proof builder checks the activity links and total event bytes.
    proof = _proof(rid, history, expected_action_sha256)
    action = await asyncio.wait_for(handle.result(follow_runs=False), timeout=10)
    require(type(action) is dict and digest(action) == expected_action_sha256,
            "completed workflow result differs from the original owner action")
    return action, {**proof, "temporal_run_id": temporal_run_id}


def verify_execution(history, rid, temporal_run_id):
    """Match the first, completed execution requested by the trusted LAB job."""
    events = history.events
    require(history.workflow_id == rid and 5 <= len(events) <= 100
            and events[0].HasField("workflow_execution_started_event_attributes")
            and events[-1].HasField("workflow_execution_completed_event_attributes"),
            "foreign or unfinished Temporal history")
    start = events[0].workflow_execution_started_event_attributes
    completed = events[-1].workflow_execution_completed_event_attributes
    require(start.original_execution_run_id == temporal_run_id
            and start.first_execution_run_id == temporal_run_id
            and not start.continued_execution_run_id
            and not completed.new_execution_run_id,
            "a different or continued Temporal run")
