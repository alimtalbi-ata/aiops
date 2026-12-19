"""Offline regression for the exact vCenter diagnostic producer profile.

Inline metadata below is synthetic, never transport evidence or a reviewed pin.
"""
import copy
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import full_enterprise_producer_pins as gate


class VCenterProducerPinsTest(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 19, tzinfo=timezone.utc)
        self.root = Path(gate.__file__).resolve().parents[3]
        self.historical = gate.read_json(self.root / ".github/lab-pins/full-enterprise-7001b19.json")
        self.pins = copy.deepcopy(self.historical)
        self.pins["source_sha"] = self.pins["producer_checkout_sha"] = "584264a8a7982edafe7579cfb1bd1f1c87e946fe"
        self.pins["producer_run"] = 50545359760
        self.reviewed = copy.deepcopy(self.pins)
        self.pin_path = self.root / ".github/lab-pins/full-enterprise-584264a.json"
        self.run, self.listing = self.metadata(self.pins)

    @staticmethod
    def metadata(pins):
        branch = "fix/enterprise-verify-regression-20261219"
        repo = {"id": gate.REPOSITORY_ID, "full_name": gate.REPOSITORY}
        run = dict(id=pins["producer_run"], head_sha=pins["source_sha"],
                   head_branch=branch, path=gate.WORKFLOW, event="push",
                   run_attempt=1, status="completed", conclusion="success",
                   repository=repo, head_repository=repo)
        artifacts = [
            dict(name=name, **record, expired=False,
                 workflow_run=dict(id=pins["producer_run"], repository_id=gate.REPOSITORY_ID,
                                   head_repository_id=gate.REPOSITORY_ID, head_branch=branch,
                                   head_sha=pins["source_sha"]))
            for name, record in pins["artifacts"].items()
        ]
        return run, dict(total_count=2, artifacts=artifacts)

    def verify(self):
        # The real pin must be populated from producer evidence; mock only its
        # reviewed local read, then exercise the actual metadata validator.
        with patch.object(gate, "read_json", return_value=self.reviewed) as read:
            try:
                return gate.verify_qualified_gamma_oci(self.pins, self.run, self.listing, now=self.now)
            finally:
                read.assert_called_once_with(self.pin_path)

    def test_exact_metadata_is_not_runtime_or_signature_qualification(self):
        result = self.verify()
        self.assertEqual(result["stage"], "METADATA_VERIFIED_ONLY")
        self.assertFalse(result["production_authorized"])
        self.assertFalse(result["signature_verified"])

    def test_previous_profile_still_accepts_reviewed_metadata(self):
        result = gate.verify_qualified_gamma_oci(
            self.historical, *self.metadata(self.historical), now=self.now)
        self.assertEqual(result["stage"], "METADATA_VERIFIED_ONLY")

    def test_wrong_branch(self):
        self.run["head_branch"] = "main"
        with self.assertRaises(ValueError):
            self.verify()

    def test_failed_producer(self):
        self.run["conclusion"] = "failure"
        with self.assertRaises(ValueError):
            self.verify()

    def test_wrong_run(self):
        self.run["id"] = self.historical["producer_run"]
        with self.assertRaises(ValueError):
            self.verify()

    def test_wrong_source(self):
        self.run["head_sha"] = self.historical["source_sha"]
        with self.assertRaises(ValueError):
            self.verify()

    def test_rerun_attempt(self):
        self.run["run_attempt"] = 2
        with self.assertRaises(ValueError):
            self.verify()

    def test_changed_artifact_digest(self):
        self.listing["artifacts"][0]["digest"] = "sha256:" + "0" * 64
        with self.assertRaises(ValueError):
            self.verify()

    def test_expired_artifact(self):
        self.listing["artifacts"][0]["expired"] = True
        with self.assertRaises(ValueError):
            self.verify()

    def test_modified_pin_argument(self):
        self.pins["bom_sha256"] = "sha256:" + "1" * 64
        with self.assertRaises(ValueError):
            self.verify()


if __name__ == "__main__":
    unittest.main()
