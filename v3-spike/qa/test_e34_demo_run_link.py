"""Focused negative contract for the E34 demo run-link verifier."""
import hashlib
import tempfile
import unittest
from pathlib import Path
from e34_demo_run_link import LinkRejected, validate, build_manifest


class DemoLinkTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "noc.png").write_bytes(b"synthetic-test-only")
        self.run = "RUN-" + "A" * 16
        self.sha = "a" * 40
        self.evidence = {"BASELINE": "EVD-" + "1" * 16, "FAULT": "EVD-" + "2" * 16, "REFRESH": "EVD-" + "3" * 16}
        self.s3 = {"snapshot": {"run": {"run_id": self.run}, "evidence": [{"run_id": self.run, "observation_role": role, "evidence_id": eid} for role, eid in self.evidence.items()]},
                   "result": "PASS", "operational_decision": "DENY",
                   "production_authorized": False, "source_sha": self.sha}
        self.gamma = {"source_sha": self.sha, "live_service_readback": True,
                      "production_authorized": False}
        self.manifest = {"schema": "E34_DEMO_RUN_LINK_V1", "run_id": self.run,
                         "source_sha": self.sha, "operational_decision": "DENY",
                         "evidence": dict(self.evidence),
                         "captures": [{"file": "noc.png",
                                       "sha256": hashlib.sha256(b"synthetic-test-only").hexdigest(),
                                       "run_id": self.run}]}
        self.gamma["live_readback"] = {"run_id": self.run, "dom_run_id": self.run, "source": "HTTP_RESPONSE", "new_http_requests": 1}
        self.gamma["run_id"] = self.run
        self.gamma["run_captures"] = [dict(x) for x in self.manifest["captures"]]

    def tearDown(self):
        self.tmp.cleanup()

    def check_reject(self):
        with self.assertRaises(LinkRejected):
            validate(self.s3, self.gamma, self.manifest, self.root)

    def test_valid_synthetic_contract(self):
        self.assertEqual(validate(self.s3, self.gamma, self.manifest, self.root)["result"], "LINKED")

    def test_noncanonical_run_rejected(self):
        self.s3["snapshot"]["run"]["run_id"] = "RUN-TEST"
        self.manifest["run_id"] = "RUN-TEST"
        self.gamma["run_id"] = "RUN-TEST"
        self.gamma["live_readback"]["run_id"] = "RUN-TEST"
        self.gamma["live_readback"]["dom_run_id"] = "RUN-TEST"
        self.gamma["run_captures"][0]["run_id"] = "RUN-TEST"
        self.manifest["captures"][0]["run_id"] = "RUN-TEST"
        self.s3["snapshot"]["evidence"] = [dict(row, run_id="RUN-TEST") for row in self.s3["snapshot"]["evidence"]]
        self.check_reject()

    def test_noncanonical_evidence_rejected(self):
        self.s3["snapshot"]["evidence"][0]["evidence_id"] = "EVD-1"
        self.manifest["evidence"]["BASELINE"] = "EVD-1"
        self.check_reject()

    def test_offline_replay_rejected(self):
        self.gamma["live_service_readback"] = False
        self.check_reject()

    def test_foreign_run_rejected(self):
        self.manifest["captures"][0]["run_id"] = "RUN-FOREIGN"
        self.check_reject()


    def test_duplicate_evidence_role_rejected(self):
        self.s3["snapshot"]["evidence"][2]["observation_role"] = "FAULT"
        self.check_reject()

    def test_duplicate_evidence_id_rejected(self):
        self.s3["snapshot"]["evidence"][2]["evidence_id"] = "EVD-" + "2" * 16
        self.check_reject()

    def test_foreign_evidence_rejected(self):
        self.manifest["evidence"]["FAULT"] = "EVD-FOREIGN"
        self.check_reject()

    def test_changed_capture_rejected(self):
        (self.root / "noc.png").write_bytes(b"changed")
        self.check_reject()

    def test_symlink_capture_rejected_even_with_matching_digest(self):
        # The target lives outside the capture directory, but its digest matches.
        with tempfile.TemporaryDirectory() as external:
            target = Path(external) / "outside.png"
            target.write_bytes((self.root / "noc.png").read_bytes())
            (self.root / "noc.png").unlink()
            (self.root / "noc.png").symlink_to(target)
            self.check_reject()

    def test_path_traversal_rejected(self):
        self.manifest["captures"][0]["file"] = "../noc.png"
        self.check_reject()

    def test_unattested_manifest_capture_rejected(self):
        self.manifest["captures"][0]["sha256"] = "0" * 64
        self.check_reject()


    def test_missing_live_http_receipt_rejected(self):
        del self.gamma["live_readback"]
        self.check_reject()

    def test_offline_dom_receipt_rejected(self):
        self.gamma["live_readback"]["new_http_requests"] = 0
        self.check_reject()

    def test_foreign_dom_run_rejected(self):
        self.gamma["live_readback"]["dom_run_id"] = "RUN-FOREIGN"
        self.check_reject()

    def test_missing_gamma_run_rejected(self):
        del self.gamma["run_id"]
        self.check_reject()

    def test_foreign_gamma_run_rejected(self):
        self.gamma["run_id"] = "RUN-FOREIGN"
        self.check_reject()


    def test_candidate_derived_from_source_receipts(self):
        candidate = build_manifest(self.s3, self.gamma, self.root)
        self.assertEqual(candidate, self.manifest)

    def test_candidate_rejects_offline_audit(self):
        self.gamma["live_service_readback"] = False
        with self.assertRaises(LinkRejected):
            build_manifest(self.s3, self.gamma, self.root)

    def test_candidate_rejects_foreign_capture(self):
        self.gamma["run_captures"][0]["run_id"] = "RUN-FOREIGN"
        with self.assertRaises(LinkRejected):
            build_manifest(self.s3, self.gamma, self.root)

    def test_production_guard_rejected(self):
        self.gamma["production_authorized"] = True
        self.check_reject()


if __name__ == "__main__":
    unittest.main()
