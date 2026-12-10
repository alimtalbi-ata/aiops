"""Only the new read gate; stub the separately tested server identity boundary."""
from contextlib import ExitStack
from dataclasses import replace
import importlib.util
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import Mock, patch

SOURCE = Path(__file__).resolve().parents[1] / "app/portal/e17_read_permission.py"


class ReadPermissionTests(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.actor = types.SimpleNamespace(issuer="lab", audience="portal",
                                           subject="reader", tenant_id="A")
        self.session = types.SimpleNamespace(identity=self.actor)
        self.binding = types.SimpleNamespace(
            _session=self.session, run_id="RUN-0000000000000001",
            incident_id="INC-CI-INGEST-" + "0" * 32, context_sha256="b" * 64,
        )
        self.identity = types.ModuleType("portal.e17_identity_binding")
        self.identity.bind = Mock(return_value=self.binding)
        self.identity.revalidate = Mock(return_value=True)
        self.identity._live_session = Mock(return_value=self.session)
        spec = importlib.util.spec_from_file_location("_e17_read_gate_test", SOURCE)
        self.m = importlib.util.module_from_spec(spec)
        self.stack.enter_context(patch.dict(sys.modules, {
            self.identity.__name__: self.identity,
            spec.name: self.m,
        }))
        spec.loader.exec_module(self.m)
        self.scope = self.m.ReadScope("lab", "portal", "reader", "A",
                                      self.binding.run_id, self.binding.incident_id,
                                      self.binding.context_sha256)
        self.grant = self.m.ReadGrant(self.scope, "e17:read", 102, False)
        self.stack.enter_context(patch.object(self.m.time, "time", return_value=101))
        self.reader = Mock(return_value=self.grant)

    def evaluate(self):
        return self.m.check_read_permission(object(), self.binding.run_id, Mock(), self.reader)

    def denied(self):
        self.assertEqual(self.evaluate(), (self.m.ReadOutcome.DENIED, None))

    def test_explicit_read_grant_reread_allows_only_private_scope(self):
        self.assertEqual(self.evaluate(), (self.m.ReadOutcome.ALLOWED, self.scope))
        self.assertEqual(self.reader.call_count, 2)
        self.assertNotIn("reader", repr(self.scope))

    def test_unbound_identity_never_consults_the_grant_store(self):
        self.identity.bind.return_value = None
        self.denied()
        self.reader.assert_not_called()

    def test_decision_grant_absence_revocation_and_expiry_are_denied(self):
        for row in (None, replace(self.grant, permission="e17:decide"),
                    replace(self.grant, revoked=True), replace(self.grant, expires_at=101)):
            with self.subTest(row=row is None):
                self.reader.return_value = row
                self.denied()

    def test_scope_must_match_each_identity_component(self):
        for field in ("issuer", "audience", "subject", "tenant", "run_id",
                      "incident_id", "context_sha256"):
            with self.subTest(field=field):
                self.reader.return_value = replace(self.grant, scope=replace(self.scope, **{field: "different"}))
                self.denied()

    def test_changed_grant_owner_or_session_breaks_the_read(self):
        self.reader.side_effect = [self.grant, replace(self.grant, expires_at=103)]
        self.denied()
        self.reader.side_effect = None
        self.identity.revalidate.return_value = False
        self.denied()
        self.identity.revalidate.return_value = True
        self.identity._live_session.return_value = object()
        self.denied()

    def test_unavailable_store_returns_no_scope(self):
        for effects in ([OSError("store unavailable")], [self.grant, OSError("store unavailable")]):
            self.reader.side_effect = effects
            self.assertEqual(self.evaluate(), (self.m.ReadOutcome.UNAVAILABLE, None))


if __name__ == "__main__":
    unittest.main()
