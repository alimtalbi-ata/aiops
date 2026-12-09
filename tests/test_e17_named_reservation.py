"""Named target reservation on the existing SQLite fence + native PG grant.

The RSA session and Policy response remain LAB fixtures; no Worker call.
"""
from contextlib import closing
import unittest
from unittest.mock import patch
import test_e17_native_permission as donor
from portal.e17_core_permission_source import read_receipt_permission
from hitl_demo import DurableApprovalGate
from lab_target_fence import LabTargetFence


class NamedReservationTests(unittest.TestCase):
    def setUp(self):
        self.fixture = donor.NativePermissionTests("test_native_ownership_and_explicit_grant_to_named_receipt")
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        f=self.fixture
        self.fence=LabTargetFence(run_id=f.rid,incident_id=f.iid,resource=f.scope.resource,
                                  context_sha256=f.scope.context_sha256)
        from dataclasses import replace
        f.fixture.ctx["lab_action"]=self.fence.scope()
        f.scope=replace(f.scope,target_id=self.fence.scope()["target_id"])
        f.grant()
        key=f.named.request(f.fixture.req,f.rid)["request_id"]
        self.receipt=f.named.decide(f.fixture.req,f.rid,key,True)
        self.gate=f.fixture.gate
        self.policy=patch("policy_demo.simulation_decision",return_value=f.fixture.policy)
        self.policy.start()
        self.addCleanup(self.policy.stop)

    def reserve(self, gate=None, reader=read_receipt_permission):
        f=self.fixture
        return (gate or self.gate).reserve_named_lab_action(
            self.receipt["receipt_id"],self.receipt["receipt_sha256"],f.iid,f.rid,
            f.fixture.ctx["evidence"],self.fence.scope(),f.rid,18001,
            read_permission=reader)

    def test_native_right_reserves_once_and_reuses_target_fence(self):
        reservation=self.reserve()
        self.assertEqual(reservation["disposition"],"RESERVED_NO_EXECUTION")
        self.assertEqual(self.fence.claim(reservation)["status"],"CLAIMED_NO_EXECUTION")
        reopened=DurableApprovalGate(self.gate.clock,require_named=True)
        again=self.reserve(reopened)
        self.assertEqual(again["disposition"],"ALREADY_RESERVED_BLOCKED")
        self.assertEqual(self.fence.claim(again)["status"],"UNKNOWN_BLOCKED")
        self.assertFalse(reservation["action_authorized"])
        self.assertFalse(reservation["production_authorized"])

    def test_revoked_after_decision_never_reserves(self):
        from shared.db import db
        with db() as c:
            c.execute("UPDATE aiops.e17_lab_decision_grants SET revoked=true")
        with self.assertRaises(ValueError):
            self.reserve()
        with closing(self.gate.clock.connect()) as c:
            self.assertIsNone(c.execute("SELECT name FROM sqlite_master WHERE name='hitl_lab_reservations'").fetchone())

    def test_wrong_mode_policy_and_unavailable_permission_denied(self):
        f=self.fixture
        legacy=DurableApprovalGate(self.gate.clock)
        with self.assertRaises(ValueError):
            self.reserve(legacy)
        with self.assertRaises(ValueError):
            self.reserve(reader=lambda _:False)
        with patch("policy_demo.simulation_decision",return_value={"policy_decision":"DENY"}):
            with self.assertRaises(ValueError):
                self.reserve()
        with self.assertRaises(ValueError):
            self.gate.reserve_lab_action(self.receipt["receipt_id"],self.receipt["receipt_sha256"],
                f.iid,f.rid,f.fixture.ctx["evidence"],self.fence.scope(),f.rid,18001)
