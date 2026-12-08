import unittest
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, Mock

from dependency_cache_temporal_readback import read_completed_temporal, temporal_history_proof
from dependency_component_archive import digest

RID = "RUN-" + "A" * 16
EXEC = "11111111-2222-4444-8888-111111111111"
ACTION = {"fixture": "completed"}


class Event:
    def __init__(self, number, field, **attributes):
        self.event_id = number
        self.field = field + "_event_attributes"
        setattr(self, self.field, NS(**attributes))

    def HasField(self, field):
        return field == self.field

    def SerializeToString(self, deterministic):
        return repr(vars(self)).encode()


class NativeTemporalReadback(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.events = [
            Event(1, "workflow_execution_started", original_execution_run_id=EXEC,
                  first_execution_run_id=EXEC, continued_execution_run_id="",
                  workflow_type=NS(name="DependencyAutonomousRecoveryWorkflow")),
            Event(2, "activity_task_scheduled", activity_type=NS(name="v3_dependency_autonomous_restore"),
                  retry_policy=NS(maximum_attempts=1)),
            Event(3, "activity_task_started", attempt=1, scheduled_event_id=2),
            Event(4, "activity_task_completed", scheduled_event_id=2, started_event_id=3),
            Event(5, "workflow_execution_completed", new_execution_run_id=""),
        ]
        self.history = NS(workflow_id=RID, events=self.events)
        self.handle = NS(fetch_history=AsyncMock(return_value=self.history),
                         result=AsyncMock(return_value=ACTION))
        self.client = NS(get_workflow_handle=Mock(return_value=self.handle))

    async def read(self, temporal_run_id=EXEC):
        return await read_completed_temporal(self.client, RID, temporal_run_id, digest(ACTION))

    async def test_exact_pinned_run_only_and_same_proof(self):
        self.assertEqual(await self.read(), (ACTION, {**temporal_history_proof(RID, ACTION, self.history), "temporal_run_id": EXEC}))
        self.client.get_workflow_handle.assert_called_once_with(RID, run_id=EXEC)
        self.handle.fetch_history.assert_awaited_once_with()
        self.handle.result.assert_awaited_once_with(follow_runs=False)

    async def test_unpinned_request_never_reaches_client(self):
        for run in (None, RID, "latest"):
            with self.subTest(run=run), self.assertRaises(ValueError):
                await self.read(run)
        self.client.get_workflow_handle.assert_not_called()

    async def test_unfinished_foreign_continued_or_retried_is_not_read_as_result(self):
        start = self.events[0].workflow_execution_started_event_attributes
        close = self.events[-1].workflow_execution_completed_event_attributes
        attempt = self.events[2].activity_task_started_event_attributes
        cases = (
            (self.history, "events", self.events[:-1]),
            (self.history, "workflow_id", "RUN-" + "B" * 16),
            (start, "original_execution_run_id", "foreign"),
            (start, "first_execution_run_id", "foreign"),
            (start, "continued_execution_run_id", "previous"),
            (close, "new_execution_run_id", "next"),
            (attempt, "attempt", 2),
        )
        for obj, key, value in cases:
            with self.subTest(key=key):
                previous = getattr(obj, key)
                try:
                    setattr(obj, key, value)
                    with self.assertRaises(ValueError):
                        await self.read()
                finally:
                    setattr(obj, key, previous)
        self.handle.result.assert_not_awaited()

    async def test_unbound_action_rejected(self):
        self.handle.result.return_value = {"fixture": "different"}
        with self.assertRaisesRegex(ValueError, "original owner action"):
            await self.read()


if __name__ == "__main__":
    unittest.main()
