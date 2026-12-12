"""Join real Temporal history and real SQLite via E32's two read-only consumers."""
from datetime import timedelta
from pathlib import Path
import tempfile
import unittest

from temporalio import activity
from temporalio.common import WorkflowIDReusePolicy
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import Worker

from dependency_cache_durable_readback import durable_owner_readback
from dependency_cache_receipt_join import join
from dependency_cache_temporal_readback import read_completed_temporal
from e32_receipt_echo_workflow import ReceiptEcho
from test_e32_sqlite_native_readback import SOURCE,RID,INC,REVIEW,TARGET,AID,FOREIGN_PIN
from test_e32_sqlite_native_readback import fixture_documents,make_fixture,digest

QUEUE="e32-joined-receipts-no-action"


@activity.defn(name="v3_dependency_autonomous_restore")
async def echo_receipt(envelope):
    return envelope["synthetic_receipt"]


class JoinedReceiptTest(unittest.IsolatedAsyncioTestCase):
    async def test_native_identity_agrees_in_temporal_join_and_sqlite(self):
        action,record=fixture_documents()
        action_hash=digest(action)
        with tempfile.TemporaryDirectory() as root:
            directory=Path(root).resolve()
            db=directory/"independent-cache-attempt.db"
            async with await WorkflowEnvironment.start_time_skipping() as env:
                async with Worker(env.client,task_queue=QUEUE,workflows=[ReceiptEcho],activities=[echo_receipt]):
                    handle=await env.client.start_workflow(ReceiptEcho.run,{"synthetic_receipt":action},id=RID,task_queue=QUEUE,
                        execution_timeout=timedelta(seconds=30),id_reuse_policy=WorkflowIDReusePolicy.REJECT_DUPLICATE)
                    pin=handle.result_run_id
                    self.assertEqual(await handle.result(follow_runs=False),action)
                # The only worker was an echo and is gone. No product worker, model or endpoint.
                result,history=await read_completed_temporal(env.client,RID,pin,action_hash)
                self.assertEqual(result,action)
                base=make_fixture(db,pin,(action,record))
                db.chmod(0o400)
                before=db.read_bytes()
                ident={k:base[k] for k in ("run_id","incident_id","review_id","target_id","resource","plan_sha256")}
                handoff=dict(ident,classification="E32_CACHE_POLICY_OWNER_READY_ONLY",source_sha=SOURCE,
                             window_seconds=10,action_authorized=False,production_authorized=False)
                # This is a deliberately synthetic input *shape* for the reader, not evidence
                # that any actual models, cache intervention or release candidate were tested.
                owner=dict(classification="V3_E32_INDEPENDENT_CACHE_OWNER_ONLY",result="OWNER_WINDOW_CLOSED",
                    scope="OWNER_AND_LOCAL_VERIFY_NOT_WORKFLOW",source_sha=SOURCE,owner_handoff=handoff,
                    production_authorized=False,learn_eligible=False,l4_ready=False,worker_executions=None,
                    temporal_executions=None,local_action_attempts=1,model_mode="PINNED_REAL_MODELS",
                    real_model_invocations=2,owner_verify=dict(status="MEASURED",verification={
                        "record":record,"record_sha256":digest(record)}))
                driver=dict(ident,classification="E32_CACHE_ACTION_HISTORY_RECIPE_ONLY",source_sha=SOURCE,
                    production_authorized=False,learn_eligible=False,verify_status="NOT_RUN",admission_id=AID,
                    action_sha256=action_hash,policy_readback_sha256=action["policy_readback_sha256"],
                    temporal_history=history)
                joined=join(owner,driver,SOURCE,"NOT_RECOVERED")
                proof=durable_owner_readback(joined,db,SOURCE,expected_temporal_run_id=pin)
                self.assertEqual(proof["joined_receipt_sha256"],digest(joined))
                self.assertEqual(proof["action_sha256"],history["receipt_sha256"])
                self.assertEqual((proof["run_id"],proof["incident_id"],proof["review_id"],proof["target_id"]),
                                 (RID,INC,REVIEW,TARGET))
                self.assertEqual(proof["temporal_run_id"],history["temporal_run_id"])
                self.assertEqual(proof["probe_successes"],dict(baseline=5,incident=0,after=0))
                self.assertEqual(proof["new_actions"],0)
                self.assertFalse(proof["signed_installation_qualified"])
                alien={**driver,"temporal_history":{**history,"temporal_run_id":FOREIGN_PIN}}
                other=join(owner,alien,SOURCE,"NOT_RECOVERED")
                with self.assertRaisesRegex(ValueError,"IDs disagree"):
                    durable_owner_readback(other,db,SOURCE,expected_temporal_run_id=FOREIGN_PIN)
                self.assertEqual(db.read_bytes(),before)
                self.assertEqual(list(directory.iterdir()),[db])


if __name__=="__main__":
    unittest.main()
