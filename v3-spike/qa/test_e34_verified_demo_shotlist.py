"""Targeted shot-list tests reuse the existing synthetic E34 fixture."""
import unittest
import test_e34_demo_run_link as fixture
from e34_demo_run_link import LinkRejected
from e34_verified_demo_shotlist import shotlist, narration_text


class VerifiedShotlistTests(unittest.TestCase):
    setUp = fixture.DemoLinkTests.setUp
    tearDown = fixture.DemoLinkTests.tearDown

    def test_verified_shotlist_is_run_bound(self):
        result = shotlist(self.s3, self.gamma, self.manifest, self.root)
        self.assertEqual(result["result"], "LINKED")
        self.assertEqual(result["run_id"], self.run)
        self.assertEqual([x["role"] for x in result["evidence"]],
                         ["BASELINE", "FAULT", "REFRESH"])
        self.assertEqual(result["screens"][0]["run_id"], self.run)
        self.assertFalse(result["narration_constraints"]["root_cause_proven"])
        self.assertFalse(result["narration_constraints"]["automatic_remediation_proven"])

    def test_narration_does_not_invent_ai_actions(self):
        output = shotlist(self.s3, self.gamma, self.manifest, self.root)
        narration = narration_text(output)
        self.assertIn(self.run, narration)
        self.assertEqual(len(narration.splitlines()), 5)
        self.assertNotIn(chr(92) + "n", narration)
        self.assertIn("refus d\u0027action", narration)
        self.assertIn("Aucune réparation automatique", narration)
        self.assertNotIn("réparé avec succès", narration)

    def test_lab_cleanup_is_distinct_from_refresh_and_automation(self):
        self.s3.update(classification="E34_INDEPENDENT_SAMPLE_LAB", action_owner="LAB_TEST_CLEANUP",
                       before=[{"status": 200}] * 3, after=[{"status": 200}] * 3)
        self.s3["snapshot"]["observations"] = {"FAULT": {
            "s3": {"triggered": True, "scenario_id": "NOVASHOP_S3_DOWN"},
            "media": [{"status": 503}] * 3}}
        result = shotlist(self.s3, self.gamma, self.manifest, self.root)
        self.assertFalse(result["narration_constraints"]["human_approval_proven"])
        self.assertIn("HTTP 503", narration_text(result))
        self.assertIn("Le test LAB", narration_text(result))
        self.s3["after"][1] = {"status": 503}
        with self.assertRaises(LinkRejected):
            shotlist(self.s3, self.gamma, self.manifest, self.root)

    def test_offline_capture_cannot_generate_shotlist(self):
        self.gamma["live_service_readback"] = False
        with self.assertRaises(LinkRejected):
            shotlist(self.s3, self.gamma, self.manifest, self.root)

    def test_tampered_capture_cannot_generate_shotlist(self):
        (self.root / "noc.png").write_bytes(b"tampered")
        with self.assertRaises(LinkRejected):
            shotlist(self.s3, self.gamma, self.manifest, self.root)


if __name__ == "__main__":
    unittest.main()
