"""Storage ledger: same private database, no rerun or action authority."""
import unittest
from contextlib import closing
from datetime import datetime,timezone
from tempfile import TemporaryDirectory
from unittest.mock import patch
from ai_invocation_ledger import InvocationLedger
from ai_runtime import AdvisoryRuntime
from test_storage_p2_twin_context import inputs,A,C,reply

def fresh():
    r,b,g=inputs()
    r["model_observations"]["observed_at"]=datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00","Z")
    return r,b,g

def challenge(role,*args,**kwargs):
    value,receipt=reply(role,*args,**kwargs)
    if role=="CRITIC":value["verdict"]="CHALLENGE_CANDIDATE"
    return value,receipt

class StorageLedgerTests(unittest.TestCase):
    def test_dispute_persisted_reopened_no_replay_and_corruption_refused(self):
        with TemporaryDirectory() as root:
            data=fresh()
            ledger=InvocationLedger(root)
            runtime=AdvisoryRuntime(ledger.clock,{"analyst":A,"critic":C})
            with patch("dual_model_advisory.call",side_effect=challenge) as call:
                out=runtime.execute_storage_persisted(lambda:data)
                self.assertEqual(call.call_count,2)
                self.assertEqual(out["record"]["review"]["state"],"DISPUTED")
                self.assertTrue(out["durable_review_persisted"])
                self.assertFalse(out["live_freshness_attested"])
                self.assertFalse(out["action_authorized"])
                reopened=InvocationLedger(root)
                self.assertEqual(reopened.storage_review_snapshot(reopened.clock,out["run_id"]),out)
                with self.assertRaisesRegex(ValueError,"previous storage attempt"):
                    reopened.execute_storage(lambda:data,A,C)
                self.assertEqual(call.call_count,2)
            with closing(ledger.clock.connect()) as db,db:
                db.execute("UPDATE ai_storage_review_attempts SET payload_hash=?",("0"*64,))
            with self.assertRaisesRegex(ValueError,"corrupt storage review"):
                ledger.storage_review_snapshot(ledger.clock,out["run_id"])

    def test_interrupted_attempt_remains_reserved(self):
        with TemporaryDirectory() as root:
            data=fresh()
            ledger=InvocationLedger(root)
            with patch("storage_p2_twin_context.review",side_effect=RuntimeError("interrupted")) as invoke:
                with self.assertRaises(RuntimeError):ledger.execute_storage(lambda:data,A,C)
                with self.assertRaisesRegex(ValueError,"previous storage attempt"):
                    ledger.execute_storage(lambda:data,A,C)
                invoke.assert_called_once()
            with self.assertRaisesRegex(ValueError,"incomplete storage review"):
                ledger.storage_review_snapshot(ledger.clock,data[0]["storage_binding"]["run_id"])
