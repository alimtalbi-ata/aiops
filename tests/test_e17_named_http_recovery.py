"""Real HTTP delay recovery via existing named target owner, PG and SQLite.

Only disposable loopback HTTP; signed session fixture and simulated Policy.
No Temporal or installed OCI claim.
"""
from dataclasses import replace
from pathlib import Path
import runpy
from statistics import median
import threading
import unittest
from unittest.mock import patch, Mock
import test_e17_native_permission as donor
from portal.e17_core_permission_source import read_receipt_permission
from shared.db import db


class NamedHTTPRecovery(unittest.TestCase):
    def setUp(self):
        self.f = donor.NativePermissionTests("test_native_ownership_and_explicit_grant_to_named_receipt")
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.fixture = runpy.run_path(str(Path(__file__).resolve().parents[1]/
                                  "v3-spike/kit/poc-multiasset-observed.py"))
        self.app = self.fixture["LabRecoveryTarget"]()
        self.addCleanup(self.app.server_close)
        self.thread = threading.Thread(target=self.app.serve_forever,daemon=True)
        self.thread.start()
        self.addCleanup(self.stop)
        self.gate = self.f.fixture.gate
        self.refs = self.f.fixture.ctx["evidence"]
        self.policy = patch("policy_demo.simulation_decision",return_value=self.f.fixture.policy)
        self.policy.start()
        self.addCleanup(self.policy.stop)

    def stop(self):
        self.app.shutdown()
        self.thread.join(5)

    def read_context(self,rid):
        return ({"run":{"run_id":rid,"incident_id":self.f.iid,"mode":"DEMO"},
                 "production_authorized":False},
                {"classification":"SYNTHETIC_LAB_CONTEXT","run_id":rid,
                 "root":self.fixture["CONFIGS"][0][0],"policy":"DENY",
                 "production_authorized":False,"evidence":self.refs})

    def bind(self):
        with self.assertRaises(ValueError):
            self.app.bind(self.gate,self.f.iid,self.f.rid,self.refs,
                          read_context=self.read_context,policy_port=18001)
        scope=self.app.bind(self.gate,self.f.iid,self.f.rid,self.refs,
                            read_context=self.read_context,policy_port=18001,
                            named_permission_reader=read_receipt_permission)
        self.f.fixture.ctx["lab_action"]=scope
        self.f.scope=replace(self.f.scope,target_id=scope["target_id"])
        self.f.grant()
        key=self.f.named.request(self.f.fixture.req,self.f.rid)["request_id"]
        approval=self.f.named.decide(self.f.fixture.req,self.f.rid,key,True)
        return approval

    def simulate(self,approval):
        return self.app.simulate(approval["receipt_id"],approval["receipt_sha256"],
                                 workflow_id=self.f.rid)

    def test_named_http_recovery_and_replay(self):
        baseline=median(self.fixture["measure"](self.app))
        self.app.inject_fault()
        degraded=median(self.fixture["measure"](self.app))
        approval=self.bind()
        denied=Mock()
        with self.assertRaises(ValueError):
            self.app.simulate_autonomous({},workflow_id=self.f.rid,consume_verified=denied)
        denied.assert_not_called()
        result=self.simulate(approval)
        self.assertEqual(result["status"],"SIMULATED")
        self.assertEqual(result["binding"]["receipt_id"],approval["receipt_id"])
        self.assertEqual(result["binding"]["receipt_sha256"],approval["receipt_sha256"])
        self.assertFalse(result["production_authorized"])
        self.assertFalse(result["executed_on_host"])
        recovered=median(self.fixture["measure"](self.app))
        self.assertGreater(degraded,baseline*2)
        self.assertLess(recovered,degraded/2)
        self.assertEqual(len(self.app.records),15)
        self.assertEqual(self.simulate(approval)["status"],"UNKNOWN_BLOCKED")
        self.assertEqual(self.app.read_action_result(result["receipt_id"]),result)
        print("E17 named HTTP medians ms:",baseline,degraded,recovered)

    def test_revoked_after_decision_target_stays_degraded(self):
        self.app.inject_fault()
        approval=self.bind()
        with db() as c:
            c.execute("UPDATE aiops.e17_lab_decision_grants SET revoked=true")
        with self.assertRaises(ValueError):
            self.simulate(approval)
        self.assertEqual(self.app.delay,self.fixture["CONFIGS"][0][-1])
        self.assertIsNone(self.app._result)
