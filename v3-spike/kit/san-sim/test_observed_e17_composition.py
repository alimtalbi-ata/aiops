"""Cross-repository LAB test. Add the #1162 app directory to PYTHONPATH."""
import unittest
from dataclasses import replace
from unittest.mock import Mock

import test_observed_e17_dossier as source

from ontap_incident_candidate import incident_candidate, incident_timeline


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

    def _project_incident(self, scope):
        verified = self.fixture.reader(scope)
        dossier = verified["dossier"]
        candidate = incident_candidate(dossier, scope=scope)
        return {"scope": scope, "dossier": {
            "candidate": candidate,
            "timeline": incident_timeline(candidate, dossier),
        }}

    def test_authorized_incident_projection_and_replay(self):
        from portal.e17_authorized_dossier_read import read_dossier_checked
        scope = self.allowed[1]
        def run():
            return read_dossier_checked(object(), scope.run_id,
                Mock(side_effect=[self.allowed, self.allowed]), self._project_incident)
        first, replay = run(), run()
        self.assertEqual(first.state.value, "ALLOWED")
        self.assertEqual(first.data, replay.data)
        self.assertEqual(first.data["candidate"]["core_run_id"], scope.run_id)
        self.assertEqual(len(first.data["timeline"]["events"]), 3)
        self.assertFalse(first.data["candidate"]["core_admitted"])
        self.assertEqual(self.fixture.adapter.read_source.call_count, 6)

    def test_revocation_after_evidence_read_blocks_incident_projection(self):
        from portal.e17_authorized_dossier_read import read_dossier_checked
        scope = self.allowed[1]
        result = read_dossier_checked(object(), scope.run_id,
            Mock(side_effect=[self.allowed, self.denied]), self._project_incident)
        self.assertEqual(result.state.value, "DENIED")
        self.assertIsNone(result.data)
        self.assertEqual(self.fixture.adapter.read_source.call_count, 3)

    def test_foreign_tenant_after_evidence_read_blocks_incident_projection(self):
        from portal.e17_authorized_dossier_read import read_dossier_checked
        scope = self.allowed[1]
        result = read_dossier_checked(object(), scope.run_id,
            Mock(side_effect=[self.allowed, self.changed]), self._project_incident)
        self.assertEqual(result.state.value, "DENIED")
        self.assertIsNone(result.data)

    def test_initial_denial_does_not_read(self):
        self.assertIsNone(self.invoke([self.denied]).data)
        self.fixture.adapter.read_source.assert_not_called()

    def test_revoke_or_changed_tenant_suppresses_result(self):
        for second in (self.denied, self.changed):
            result = self.invoke([self.allowed, second])
            self.assertEqual(result.state.value, "DENIED")
            self.assertIsNone(result.data)
