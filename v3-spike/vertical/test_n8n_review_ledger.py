"""Reuses existing real HTTP fixture transport; tests persistence, not inference quality."""
import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from ai_invocation_ledger import InvocationLedger
from enterprise_clock import EnterpriseClock
from core.v3_n8n_admission import project_admission
from test_n8n_measured_handoff import RID,ROW,TOKEN
from test_n8n_review_transport import provider
import n8n_measured_handoff as m

class DurableN8n(unittest.TestCase):
    def test_completed_dispute_reopen_without_replay(self):
        with tempfile.TemporaryDirectory() as root:
            ledger=InvocationLedger(Path(root))
            admission=project_admission(RID,ROW)
            with provider("fixture-a","SELECT_CANDIDATE") as (a,ar),provider("fixture-c","CHALLENGE_CANDIDATE") as (c,cr):
                with patch.object(m,"get_json",return_value=admission):
                    out=ledger.execute_n8n_review(18110,TOKEN,RID,a,c)
                    with self.assertRaises(ValueError):ledger.execute_n8n_review(18110,TOKEN,RID,a,c)
                self.assertEqual((len(ar),len(cr)),(1,1))
            self.assertEqual(out["review"]["state"],"DISPUTED")
            self.assertEqual(out["incident_id"],ROW[1])
            self.assertIs(out["durable_review_persisted"],True)
            self.assertIs(out["action_authorized"],False)
            self.assertEqual(InvocationLedger.n8n_review_snapshot(EnterpriseClock.open_historical(Path(root)),RID),out)
    def test_incomplete_reservation_survives_reopen(self):
        with tempfile.TemporaryDirectory() as root:
            ledger=InvocationLedger(Path(root))
            with provider("fixture-a","SELECT_CANDIDATE") as (a,ar),provider("fixture-c","AGREE_CANDIDATE") as (c,cr):
                with patch.object(m,"get_json",return_value=project_admission(RID,ROW)),patch.object(m,"review_only",side_effect=RuntimeError("interrupted")) as call:
                    with self.assertRaises(RuntimeError):ledger.execute_n8n_review(18110,TOKEN,RID,a,c)
                    with self.assertRaises(ValueError):InvocationLedger(Path(root)).execute_n8n_review(18110,TOKEN,RID,a,c)
                    self.assertEqual(call.call_count,1)
                self.assertEqual((len(ar),len(cr)),(0,0))
            with self.assertRaises(ValueError):InvocationLedger.n8n_review_snapshot(EnterpriseClock.open_historical(Path(root)),RID)
