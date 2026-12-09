"""Named decision on real SQLite HITL storage; RSA fixture, simulated grants."""
from contextlib import closing
from dataclasses import replace
import time
import unittest
from unittest.mock import Mock, patch
import test_e17_identity_binding as donor
import test_hitl_demo as legacy
from hitl_demo import DurableApprovalGate
from e17_scoped_submission import ScopedSubmission
from portal.e17_decision_permission import DecisionGrant
from portal.e17_named_decision import NamedDecision


class NamedTests(unittest.TestCase):
    def setUp(self):
        self.identity = donor.E17IdentityBindingTests("test_exact_session_and_scope_then_revalidate")
        self.identity.setUp()
        self.addCleanup(self.identity.doCleanups)
        self.lab = legacy.DurableHITLTest("test_receipt_reopen_and_backup")
        self.lab.setUp()
        self.addCleanup(self.lab.doCleanups)
        self.gate = DurableApprovalGate(self.lab.clock, require_named=True)
        self.req = self.identity.request(self.identity.login())
        self.run = self.lab.run
        self.ctx = {"run_id":self.run,"incident_id":self.lab.incident,"mode":"DEMO",
                    "evidence":self.lab.refs,"lab_action":{"action":"RESET_LAB_HTTP_DELAY",
                    "resource":"NODE-CI-ROOT","target_id":"c"*32}}
        self.policy = {"policy_decision":"SIMULATE","simulation_only":True,
                       "operational_decision":"DENY","executed_on_host":False,"production_authorized":False}
        self.post = Mock()
        self.scoped = ScopedSubmission(self.gate, Mock(clock=self.lab.clock),
                                       lambda _:self.ctx, lambda _:self.policy, self.post)
        self.reader = Mock(side_effect=lambda s:DecisionGrant(s,"e17:decide",int(time.time())+600,False))
        self.ownership = Mock(return_value="ACME")
        self.named = NamedDecision(self.scoped,self.ownership,self.reader)

    def count(self):
        with closing(self.lab.clock.connect()) as c:
            return c.execute("SELECT COUNT(*) FROM hitl_decision_receipts").fetchone()[0]

    def test_named_receipt_reopens_and_cannot_use_legacy_submission(self):
        key = self.named.request(self.req,self.run)["request_id"]
        receipt = self.named.decide(self.req,self.run,key,True)
        self.assertEqual(receipt["decision"],"SIMULATE_ONLY")
        stored = DurableApprovalGate(self.lab.clock,require_named=True).read_receipt(receipt["receipt_id"])
        self.assertEqual(stored["receipt_sha256"],receipt["receipt_sha256"])
        self.assertEqual(stored["record"]["named_actor"]["subject"],"operator-123")
        self.assertEqual(stored["record"]["named_actor"]["tenant"],"ACME")
        self.assertEqual(stored["record"]["decision_permission"],"e17:decide")
        self.assertFalse(stored["record"]["production_authorized"])
        self.assertNotIn(key,str(stored))
        with patch("policy_demo.simulation_decision",return_value=self.policy), self.assertRaises(ValueError):
            self.gate.reserve_lab_action(receipt["receipt_id"],receipt["receipt_sha256"],self.lab.incident,
                                         self.run,self.lab.refs,self.ctx["lab_action"],self.run,18001)
        self.assertEqual(self.named.decide(self.req,self.run,key,True)["decision"],"DENY")
        self.assertEqual(self.count(),1)
        self.post.assert_not_called()

    def test_revocation_no_receipt_and_anonymous_cannot_decide(self):
        key = self.named.request(self.req,self.run)["request_id"]
        self.assertEqual(self.gate.decide(key,self.lab.incident,self.run,self.lab.refs,True,
                                         lab_action=self.ctx["lab_action"])["decision"],"DENY")
        self.reader.side_effect = lambda s:None
        with self.assertRaises(PermissionError):
            self.named.decide(self.req,self.run,key,True)
        self.assertEqual(self.count(),0)
        self.post.assert_not_called()

    def test_other_subject_and_evidence_cannot_consume(self):
        key = self.named.request(self.req,self.run)["request_id"]
        original = self.ctx["evidence"]
        self.ctx["evidence"] = [dict(original[0],payload_hash="e"*64),original[1]]
        self.assertEqual(self.named.decide(self.req,self.run,key,True)["decision"],"DENY")
        self.ctx["evidence"] = original
        # A named request is owned by its initial authenticated subject.
        wrong = {"issuer":"https://idp.example.test/realms/acme","audience":"aiops2-portal",
                 "subject":"other","tenant":"ACME"}
        self.assertEqual(self.gate.decide(key,self.lab.incident,self.run,self.lab.refs,True,
                            lab_action=self.ctx["lab_action"],named_actor=wrong,recheck=lambda:wrong)["decision"],"DENY")
        self.assertEqual(self.count(),0)

    def test_final_recheck_and_explicit_refusal(self):
        key = self.named.request(self.req,self.run)["request_id"]
        actor = {"issuer":"https://idp.example.test/realms/acme","audience":"aiops2-portal",
                 "subject":"operator-123","tenant":"ACME"}
        self.assertEqual(self.gate.decide(key,self.lab.incident,self.run,self.lab.refs,True,
                            lab_action=self.ctx["lab_action"],named_actor=actor,recheck=lambda:None)["decision"],"DENY")
        self.assertEqual(self.count(),0)
        denied = self.named.decide(self.req,self.run,key,False)
        self.assertEqual(denied["decision"],"DENY")
        self.assertEqual(self.gate.read_receipt(denied["receipt_id"])["record"]["named_actor"],actor)
