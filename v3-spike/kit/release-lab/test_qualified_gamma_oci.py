"""Negative transport admission tests; no Docker or network."""
import copy
import unittest
from datetime import datetime, timezone
from pathlib import Path
from full_enterprise_producer_pins import read_json, verify_qualified_gamma_oci

class QualifiedGammaTests(unittest.TestCase):
    def setUp(self):
        self.pins = read_json(Path(__file__).resolve().parents[3] / ".github/lab-pins/full-enterprise-19b752ae.json")
        self.now = datetime(2026, 12, 19, tzinfo=timezone.utc)
        self.repo = {"id": 1424325332, "full_name": "alimtalbi-ata/aiops"}
        self.branch = "v3-spike/po-enterprise-convergence-20261211"
        self.run = dict(id=50346794493, head_sha=self.pins["source_sha"], head_branch=self.branch,
                        path=".github/workflows/v3-full-enterprise-release.yml", event="push",
                        run_attempt=1, status="completed", conclusion="success",
                        repository=self.repo, head_repository=self.repo)
        self.listing = {"total_count": 2, "artifacts": [
            dict(row, name=name, expired=False, workflow_run=dict(id=50346794493,
                repository_id=1424325332, head_repository_id=1424325332,
                head_branch=self.branch, head_sha=self.pins["source_sha"]))
            for name, row in self.pins["artifacts"].items()]}

    def verify(self):
        return verify_qualified_gamma_oci(self.pins, self.run, self.listing, now=self.now)

    def test_exact_metadata(self):
        result = self.verify()
        self.assertEqual(result["stage"], "METADATA_VERIFIED_ONLY")
        self.assertFalse(result["production_authorized"])
        self.assertFalse(result["signature_verified"])

    def test_foreign_key(self):
        self.pins["public_der_sha256"] = "sha256:" + "0"*64
        with self.assertRaises(ValueError): self.verify()

    def test_foreign_source(self):
        self.run["head_sha"] = "0"*40
        with self.assertRaises(ValueError): self.verify()

    def test_foreign_artifact(self):
        self.listing["artifacts"][0]["digest"] = "sha256:" + "0"*64
        with self.assertRaises(ValueError): self.verify()

    def test_expired(self):
        self.now = datetime(2027, 1, 2, tzinfo=timezone.utc)
        with self.assertRaises(ValueError): self.verify()

    def test_failed_run(self):
        self.run["conclusion"] = "failure"
        with self.assertRaises(ValueError): self.verify()

if __name__ == "__main__":
    unittest.main()
