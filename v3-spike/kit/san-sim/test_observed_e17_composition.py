"""Cross-repository LAB test. Add the #1162 app directory to PYTHONPATH."""
import unittest
from dataclasses import replace
from unittest.mock import Mock

import test_observed_e17_dossier as source


class E17CompositionTests(unittest.TestCase):
    def setUp(self):
        try:
            from portal.e17_read_scope import ReadOutcome, ReadScope
            from portal.e17_authorized_dossier_read import read_dossier_checked
        except ModuleNotFoundError as exc:
            if exc.name not in ("portal", "portal.e17_read_scope",
                                "portal.e17_authorized_dossier_read"):
                raise
            self.skipTest("requires #1162 portal on PYTHONPATH")
        self.fixture = source.ReaderTests()
        self.fixture.setUp()
        scope = ReadScope(**vars(self.fixture.scope))
        self.fixture.row["scope"] = scope
        self.allowed = (ReadOutcome.ALLOWED, scope)
        self.denied = (ReadOutcome.DENIED, None)
        self.changed = (ReadOutcome.ALLOWED, replace(scope, tenant="other"))
        self.invoke = lambda decisions: read_dossier_checked(
            object(), scope.run_id, Mock(side_effect=decisions), self.fixture.reader)

    def test_allowed(self):
        result = self.invoke([self.allowed, self.allowed])
        self.assertEqual(result.state.value, "ALLOWED")
        self.assertEqual(result.data["incident_id"], self.allowed[1].incident_id)
        self.assertNotIn("scope", result.data)

    def test_initial_denial_does_not_read(self):
        self.assertIsNone(self.invoke([self.denied]).data)
        self.fixture.adapter.read_source.assert_not_called()

    def test_revoke_or_changed_tenant_suppresses_result(self):
        for second in (self.denied, self.changed):
            result = self.invoke([self.allowed, second])
            self.assertEqual(result.state.value, "DENIED")
            self.assertIsNone(result.data)
