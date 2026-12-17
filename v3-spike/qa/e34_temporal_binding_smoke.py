"""Disposable Temporal test. The activity echoes synthetic data without any service action."""
import unittest
from datetime import datetime, timezone
from copy import deepcopy
from uuid import uuid4

from temporalio import activity
from temporalio.client import Client
from temporalio.worker import Worker

from worker.v3_boundary_workflow import NovaShopS3RecoveryWorkflow
from novashop_temporal_history import bind_effect, read_history, validate


@activity.defn(name="v3_novashop_s3_restore")
async def echo(admission: dict) -> dict:
    now = datetime.now(timezone.utc).isoformat()
    return {**admission, "synthetic": True, "consumed_at": now, "completed_at": now,
            "production_authorized": False}


class WorkerBinding(unittest.IsolatedAsyncioTestCase):
    async def test_server_history(self):
        queue = "aiops-v3-boundary"
        identity = "aiops-v3-" + uuid4().hex
        client = await Client.connect("temporal:7233", identity=identity)
        other = await Client.connect("temporal:7233", identity="aiops-v3-" + uuid4().hex)
        admission = {"admission_id": "LAB-" + uuid4().hex, "review_id": "NSP-" + uuid4().hex,
                     "admission_sha256": "a" * 64, "plan_sha256": "b" * 64}
        async with Worker(client, identity=identity, task_queue=queue,
                          workflows=[NovaShopS3RecoveryWorkflow], activities=[echo]):
            for sender in (client, other):
                rid = "RUN-" + uuid4().hex[:16].upper()
                handle = await sender.start_workflow(NovaShopS3RecoveryWorkflow.run, admission,
                                                     id=rid, task_queue=queue)
                if sender is other:
                    with self.assertRaisesRegex(ValueError, "foreign worker"):
                        await read_history(client, rid)
                    continue
                report = await read_history(client, rid)
                self.assertEqual(report["result"], await handle.result())
                self.assertEqual(report, await read_history(client, rid))
                events = (await handle.fetch_history()).events
                selected = validate(events)
                for change in ({"plan_sha256": "c" * 64}, {"consumed_at": "2000-01-01T00:00:00Z"},
                               {"completed_at": "2100-01-01T00:00:00Z"}):
                    with self.subTest(change=change), self.assertRaises(ValueError):
                        bind_effect(selected, admission, {**report["result"], **change})
                for field in ("activity_task_started", "activity_task_completed",
                              "activity_task_scheduled", "workflow_execution_completed"):
                    with self.subTest(field=field):
                        changed = deepcopy(events)
                        attr = getattr(validate(changed)[field], field + "_event_attributes")
                        if field == "activity_task_scheduled":
                            attr.input.payloads[0].data = b"{}"
                        elif field == "workflow_execution_completed":
                            attr.result.payloads[0].data = b"{}"
                        else:
                            attr.identity = other.identity
                        with self.assertRaises(ValueError):
                            validate(changed)


if __name__ == "__main__":
    unittest.main(verbosity=2)
