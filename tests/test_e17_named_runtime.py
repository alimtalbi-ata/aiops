"""Narrow launcher gate and no-retry journal wait; no network or TLS fixture."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch, Mock
from contextlib import closing
from enterprise_clock import EnterpriseClock
from e17_submission_journal import SubmissionJournal
from portal.e17_named_runtime import preflight, wait_submission


class RuntimeGate(unittest.TestCase):
    def test_explicit_profile_required_before_tls_or_run(self):
        with patch.dict("os.environ",{},clear=True):
            with self.assertRaises(ValueError):
                preflight()

    def test_only_confirmed_submission_unblocks_readback_no_retry(self):
        with TemporaryDirectory() as tmp:
            clock=EnterpriseClock(Path(tmp).resolve())
            SubmissionJournal(clock)
            rid="RUN-"+"A"*16
            binding=("HITL-"+"b"*32,"c"*64)
            server=Mock(should_exit=False)
            thread=Mock()
            thread.is_alive.return_value=True
            with closing(clock.connect()) as c,c:
                c.execute("INSERT INTO e17_submission_attempts VALUES (?,?,?,'UNKNOWN')",(rid,*binding))
            with self.assertRaises(TimeoutError):
                wait_submission(clock,rid,server,thread,timeout=0)
            with closing(clock.connect()) as c,c:
                self.assertEqual(c.execute("SELECT state FROM e17_submission_attempts").fetchone(),("UNKNOWN",))
                c.execute("UPDATE e17_submission_attempts SET state='SUBMITTED'")
            self.assertEqual(wait_submission(clock,rid,server,thread,timeout=1),binding)

    def test_owner_readback_exact_sqlite_and_no_retry(self):
        import json
        from types import SimpleNamespace
        from portal.e17_live_reconcile import owner_readback
        from portal.e17_measured_episode import MeasuredEpisode
        from portal.e17_named_owner import NamedEpisode
        from core.v3_e17_reconcile import digest
        from hitl_demo import DurableApprovalGate
        with TemporaryDirectory() as tmp:
            clock=EnterpriseClock(Path(tmp).resolve())
            journal=SubmissionJournal(clock)
            gate=DurableApprovalGate(clock,require_named=True)
            # Initialize via the existing owner storage helper, not a second schema.
            gate._prepare_storage()
            rid="RUN-"+"A"*16
            iid="INC-CI-INGEST-"+"a"*32
            scope={"action":"RESET_LAB_HTTP_DELAY","resource":"NODE-CI-ROOT","target_id":"b"*32}
            hitl={"classification":"SYNTHETIC_HITL_DECISION_RECEIPT","receipt_id":"HITL-"+"c"*32,
                  "decision":"SIMULATE_ONLY","decision_permission":"e17:decide","named_actor":{"issuer":"issuer","audience":"client","subject":"fixture","tenant":"ACME"},
                  "lab_action":scope,"operational_decision":"DENY","production_authorized":False,"executed_on_host":False}
            binding={"run_id":rid,"workflow_id":rid,"incident_id":iid,"receipt_id":hitl["receipt_id"],
                     "receipt_sha256":digest(hitl),"context_sha256":"d"*64,"lab_action":scope}
            reservation={"classification":"SYNTHETIC_LAB_RESERVATION","binding":binding,"production_authorized":False}
            receipt={"receipt_id":"ACT-"+"e"*32,"binding":binding}
            target=Mock()
            target.read_action_result.return_value=receipt
            ep=NamedEpisode(rid,iid,scope["target_id"],SimpleNamespace(scoped=SimpleNamespace(gate=gate,journal=journal)))
            live=MeasuredEpisode(ep,None,target,(),(),None,None)
            native={"workflow_id":rid,"temporal_run_id":"11111111-2222-4444-8888-111111111111","action_receipt_sha256":digest(receipt)}
            with closing(clock.connect()) as c,c:
                c.execute("INSERT INTO hitl_decision_receipts VALUES (?,?,?)",(hitl["receipt_id"],json.dumps(hitl),digest(hitl)))
                c.execute("CREATE TABLE hitl_lab_reservations (run_id TEXT PRIMARY KEY, receipt_id TEXT, target_id TEXT, payload TEXT, payload_hash TEXT)")
                c.execute("INSERT INTO hitl_lab_reservations VALUES (?,?,?,?,?)",(rid,hitl["receipt_id"],scope["target_id"],json.dumps(reservation),digest(reservation)))
                c.execute("INSERT INTO e17_submission_attempts VALUES (?,?,?,'SUBMITTED')",(rid,hitl["receipt_id"],digest(hitl)))
            p=owner_readback(live,receipt,native)
            self.assertEqual(p["hitl"],hitl)
            self.assertEqual(p["reservation"],reservation)
            self.assertEqual(p["journal"]["state"],"SUBMITTED")
            with closing(clock.connect()) as c,c:
                c.execute("UPDATE e17_submission_attempts SET state='UNKNOWN'")
            with self.assertRaises(ValueError):
                owner_readback(live,receipt,native)
            with closing(clock.connect()) as c:
                self.assertEqual(c.execute("SELECT state FROM e17_submission_attempts").fetchone(),("UNKNOWN",))
