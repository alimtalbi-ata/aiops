"""Named E17 one-attempt admission using native DBs; simulated Worker transport."""
from contextlib import closing
import unittest
from unittest.mock import Mock, patch
import test_e17_named_reservation as donor
from e17_submission_journal import SubmissionJournal
from shared.db import db


class NamedSubmissionTests(unittest.TestCase):
    def setUp(self):
        self.fixture = donor.NamedReservationTests("test_native_right_reserves_once_and_reuses_target_fence")
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        f = self.fixture.fixture
        self.named = f.named
        self.req = f.fixture.req
        self.rid = f.rid
        self.clock = f.fixture.gate.clock
        self.named.scoped.journal = SubmissionJournal(self.clock)
        self.approval = {k:self.fixture.receipt[k] for k in ("receipt_id","receipt_sha256")}
        self.post = Mock(return_value=(200, {"classification":"V3_E17_PRODUCT_WORKER_SUBMITTED",
                        "workflow_id":self.rid,"run_id":self.rid,"executor":"temporal",
                        "production_authorized":False}))
        self.named.scoped.post = self.post

    def rows(self):
        with closing(self.clock.connect()) as c:
            return c.execute("SELECT state FROM e17_submission_attempts").fetchall()

    def submit(self):
        return self.named.submit(self.req,self.rid,self.approval)

    def test_exact_named_receipt_submits_once_and_target_rechecks(self):
        def dispatch(*args):
            self.assertEqual(self.rows()[0][0],"UNKNOWN")
            self.assertEqual(args,("worker",815,"/api/v3/lab/e17/start/"+self.rid,self.approval))
            reservation=self.fixture.reserve()
            self.assertEqual(self.fixture.fence.claim(reservation)["status"],"CLAIMED_NO_EXECUTION")
            return 200,{"classification":"V3_E17_PRODUCT_WORKER_SUBMITTED","workflow_id":self.rid,
                        "run_id":self.rid,"executor":"temporal","production_authorized":False}
        self.post.side_effect=dispatch
        self.assertEqual(self.submit()["state"],"SUBMITTED")
        self.assertEqual(self.submit()["disposition"],"ALREADY_ATTEMPTED")
        self.post.assert_called_once()
        self.assertEqual(self.rows()[0][0],"SUBMITTED")

    def test_revocation_after_decision_refuses_before_journal(self):
        with db() as c:
            c.execute("UPDATE aiops.e17_lab_decision_grants SET revoked=true")
        with self.assertRaises(PermissionError):
            self.submit()
        self.assertEqual(self.rows(),[])
        self.post.assert_not_called()

    def test_policy_denied_or_foreign_digest_never_dispatches(self):
        original=self.approval
        self.approval={**original,"receipt_sha256":"0"*64}
        with self.assertRaises(PermissionError):
            self.submit()
        self.approval=original
        self.named.scoped.check_policy=lambda _:{"policy_decision":"DENY"}
        with self.assertRaises(ValueError):
            self.submit()
        self.assertEqual(self.rows(),[])
        self.post.assert_not_called()

    def test_ambiguous_dispatch_remains_unknown_and_never_retries(self):
        self.post.side_effect=TimeoutError
        self.assertEqual(self.submit()["state"],"UNKNOWN")
        self.assertEqual(self.submit()["disposition"],"ALREADY_ATTEMPTED")
        self.post.assert_called_once()
        self.assertEqual(self.rows()[0][0],"UNKNOWN")
