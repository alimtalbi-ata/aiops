"""E33 scope/approval-reader tests with fixture sessions; no grant issuance."""
from dataclasses import replace
import importlib.util
from pathlib import Path
import sys
import time
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import patch

identity = ModuleType("portal.e17_identity_binding")
identity._live_session = lambda _: None
path = Path(__file__).with_name("e33_decision_permission.py")
spec = importlib.util.spec_from_file_location("e33_scope_under_test", path)
m = importlib.util.module_from_spec(spec)
with patch.dict(sys.modules, {identity.__name__: identity, spec.name: m}):
    spec.loader.exec_module(m)

RUN = "RUN-" + "A"*16

class Permission(unittest.TestCase):
    def setUp(self):
        self.plan = {"classification":"N8N_ENTERPRISE_PROXY_PRIVATE_PREFLIGHT_ONLY",
                     "profile":m.PROFILE, "action_authorized":False, "operational_decision":"DENY",
                     "production_authorized":False, "run_id":RUN,
                     "incident_id":"INC-N8N-LAB-VCENTER_API_DOWN-CHECK1", "target_id":"b"*32,
                     "review_record_sha256":"a"*64, "deadline_monotonic_ns":time.monotonic_ns()+10**10}
        self.review = "N8N-" + m.digest([RUN, self.plan["review_record_sha256"]])[:32]
        self.actor = SimpleNamespace(issuer="fixture-issuer", audience="fixture-aud",
                                     subject="fixture-subject", tenant_id="synthetic-demo")
        self.session = SimpleNamespace(identity=self.actor)
        self.live = patch.object(m, "_live_session", lambda _: self.session)
        self.live.start()
        self.addCleanup(self.live.stop)
        self.tenant = "synthetic-demo"

    def bind(self, fn):
        return m.bind_actor_reader(object(), self.review, lambda _: dict(self.plan),
                                   lambda incident, run: self.tenant, fn)

    def grant(self, scope, permission=m.PERMISSION, revoked=False, expires_at=None):
        return m.DecisionGrant(scope, permission,
                               int(time.time())+30 if expires_at is None else expires_at, revoked)

    def test_explicit_scope_grant_returns_only_identity(self):
        reads = []
        def read(scope):
            reads.append(scope)
            return self.grant(scope)
        self.assertEqual(self.bind(read)(m.PERMISSION), {"issuer":"fixture-issuer",
                         "audience":"fixture-aud","subject":"fixture-subject","tenant":"synthetic-demo"})
        self.assertEqual(len(reads),2)
        self.assertEqual(reads[0].plan_sha256, m.digest(self.plan))
        self.assertEqual(reads[0].run_id, RUN)

    def test_tenant_equality_without_grant_and_e17_grant_are_refused(self):
        for reader in (lambda _: None, lambda s: self.grant(s,"e17:decide"),
                       lambda s: self.grant(s, revoked=True), lambda s: self.grant(s, expires_at=0),
                       lambda s: self.grant(replace(s, target_id="c"*32))):
            with self.assertRaises(ValueError):
                self.bind(reader)(m.PERMISSION)

    def test_expired_session_or_changed_plan_refused_before_grant(self):
        read = self.bind(self.grant)
        self.plan["target_id"] = "c"*32
        with self.assertRaises(ValueError):
            read(m.PERMISSION)
        self.session = None
        with self.assertRaises(ValueError):
            self.bind(self.grant)

    def test_grant_revocation_during_second_read_is_refused(self):
        reads = []
        def read(scope):
            reads.append(scope)
            return self.grant(scope, revoked=len(reads)>1)
        with self.assertRaises(ValueError):
            self.bind(read)(m.PERMISSION)

if __name__ == "__main__":
    unittest.main()
