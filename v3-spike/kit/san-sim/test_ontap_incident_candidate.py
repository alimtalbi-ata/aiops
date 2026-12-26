"""Minimal isolated contract tests; no Core/Enterprise writes."""
import unittest

from ontap_incident_candidate import incident_candidate


def dossier():
    return {
        "synthetic_ui_fixture": True,
        "production_authorized": False,
        "incident_id": "INC-ONTAP-01",
        "presentation": {"observations": [
            {"evidence_id": "EVD-" + format(i, "016X"), "revision": i}
            for i in (1, 2, 3)
        ]},
    }


class IncidentCandidateTests(unittest.TestCase):
    def test_deterministic_replay(self):
        a = incident_candidate(dossier())
        self.assertEqual(a, incident_candidate(dossier()))
        self.assertFalse(a["core_admitted"])
        self.assertFalse(a["diagnosis_executed"])
        self.assertFalse(a["remediation_executed"])

    def test_missing_phase_denied(self):
        d = dossier()
        d["presentation"]["observations"].pop()
        with self.assertRaises(ValueError):
            incident_candidate(d)

    def test_duplicate_evidence_denied(self):
        d = dossier()
        d["presentation"]["observations"][1]["evidence_id"] = d["presentation"]["observations"][0]["evidence_id"]
        with self.assertRaises(ValueError):
            incident_candidate(d)

    def test_unordered_revisions_denied(self):
        d = dossier()
        d["presentation"]["observations"][1]["revision"] = 0
        with self.assertRaises(ValueError):
            incident_candidate(d)

    def test_untrusted_or_live_denied(self):
        for field, value in (("synthetic_ui_fixture", False), ("production_authorized", True)):
            d = dossier()
            d[field] = value
            with self.assertRaises(ValueError):
                incident_candidate(d)

    def test_changed_evidence_changes_fingerprint(self):
        d = dossier()
        d["presentation"]["observations"][2]["evidence_id"] = "EVD-FFFFFFFFFFFFFFFF"
        self.assertNotEqual(incident_candidate(d)["fingerprint"], incident_candidate(dossier())["fingerprint"])


if __name__ == "__main__":
    unittest.main()
