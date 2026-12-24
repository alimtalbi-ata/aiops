"""Targeted tests for the read-only incident playability audit."""
import csv
import tempfile
import unittest
from pathlib import Path
from audit_incident_playability import audit

FIELDS = ["scenario_id", "execution_mode", "actual_recovery", "actual_duration_s", "evidence_source", "evidence_class"]

class PlayabilityAuditTest(unittest.TestCase):
    def run_matrix(self, rows):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "matrix.csv"
            with path.open("w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=FIELDS)
                writer.writeheader()
                writer.writerows(rows)
            return audit(path)

    def test_modeled_success_is_not_physical_proof(self):
        result = self.run_matrix([dict(zip(FIELDS, ["DNS_FAILURE", "DOCUMENTED_ONLY", "N/M", "N/M", "test_model.py", "MODEL_GENERATED"]))])
        self.assertEqual(result["counts"], {"NOT_PROVEN_END_TO_END": 1})

    def test_execution_receipt_requires_independent_review(self):
        result = self.run_matrix([dict(zip(FIELDS, ["DNS_FAILURE", "PHYSICAL_LAB", "RECOVERED", "12", "actions/runs/123", "MEASURED"]))])
        self.assertEqual(result["scenarios"][0]["playability"], "EVIDENCE_REVIEW_REQUIRED")

    def test_duplicate_ids_rejected(self):
        row = dict(zip(FIELDS, ["DNS_FAILURE", "DOCUMENTED_ONLY", "N/M", "N/M", "model", "MODEL_GENERATED"]))
        with self.assertRaises(ValueError):
            self.run_matrix([row, row])

    def test_invalid_duration_never_becomes_reviewable(self):
        for duration in ("N/M", "", "-1", "NaN", "inf", "not-a-number"):
            with self.subTest(duration=duration):
                row = dict(zip(FIELDS, ["DNS_FAILURE", "PHYSICAL_LAB", "RECOVERED", duration, "actions/runs/123", "MEASURED"]))
                self.assertEqual(self.run_matrix([row])["counts"], {"NOT_PROVEN_END_TO_END": 1})

    def test_placeholder_or_modeled_evidence_never_becomes_reviewable(self):
        for source, evidence_class in (("N/M", "MEASURED"), ("N/A", "MEASURED"), ("actions/runs/123", " MODEL_GENERATED "), ("actions/runs/123", "")):
            with self.subTest(source=source, evidence_class=evidence_class):
                row = dict(zip(FIELDS, ["DNS_FAILURE", "PHYSICAL_LAB", "VERIFIED", "12", source, evidence_class]))
                self.assertEqual(self.run_matrix([row])["counts"], {"NOT_PROVEN_END_TO_END": 1})

if __name__ == "__main__":
    unittest.main()
