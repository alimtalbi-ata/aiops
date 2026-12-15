"""Pure preflight tests; no fake live GAMMA claim or browser fixture."""
import unittest
from e34_gamma_live_http_dom import validate_target, extract_run, validate_live_payload, evidence_identity


class LiveCollectorPreflightTests(unittest.TestCase):
    def setUp(self):
        self.args = ("http://127.0.0.1:18080/operator.html",
                     "http://127.0.0.1:18080/api/runs/RUN-0123456789ABCDEF",
                     "RUN-0123456789ABCDEF", "a" * 40, "#run-id")

    def test_measured_s3_snapshot_run(self):
        self.assertEqual(extract_run({"snapshot": {"run": {"run_id": "RUN-0123456789ABCDEF"}}}), "RUN-0123456789ABCDEF")

    def test_nested_core_http_run(self):
        self.assertEqual(extract_run({"core": {"run": {"run_id": "RUN-0123456789ABCDEF"}}}), "RUN-0123456789ABCDEF")

    def test_missing_core_http_run(self):
        self.assertIsNone(extract_run({"classification": "SYNTHETIC_CANONICAL_RUN"}))


    def measured(self):
        return {"classification": "E34_INDEPENDENT_SAMPLE_LAB", "result": "PASS",
                "operational_decision": "DENY", "production_authorized": False,
                "snapshot": {"run": {"run_id": self.args[2]},
                             "evidence": [{"run_id": self.args[2], "observation_role": role,
                                           "evidence_id": "EVD-" + format(i, "016X")}
                                          for i, role in enumerate(("BASELINE", "FAULT", "REFRESH"))]}}

    def test_measured_e34_s3_payload_accepted(self):
        self.assertEqual(validate_live_payload(self.measured(), self.args[2], evidence_identity(self.measured())), self.args[2])

    def test_conflicting_root_and_snapshot_run_rejected(self):
        payload = self.measured()
        payload["run_id"] = "RUN-FFFFFFFFFFFFFFFF"
        with self.assertRaises(ValueError):
            validate_live_payload(payload, self.args[2])

    def test_missing_measured_snapshot_rejected(self):
        payload = self.measured()
        payload.pop("snapshot")
        payload["run_id"] = self.args[2]
        with self.assertRaises(ValueError):
            validate_live_payload(payload, self.args[2])

    def test_foreign_http_source_sha_rejected(self):
        payload = self.measured()
        payload["source_sha"] = "b" * 40
        with self.assertRaises(ValueError):
            validate_live_payload(payload, self.args[2], evidence_identity(payload), "a" * 40)

    def test_duplicate_evidence_role_rejected(self):
        payload = self.measured()
        payload["snapshot"]["evidence"][1]["observation_role"] = "BASELINE"
        with self.assertRaises(ValueError):
            evidence_identity(payload)

    def test_malformed_evidence_id_rejected(self):
        payload = self.measured()
        payload["snapshot"]["evidence"][1]["evidence_id"] = "EVD-1"
        with self.assertRaises(ValueError):
            evidence_identity(payload)

    def test_foreign_evidence_rejected(self):
        payload = self.measured()
        payload["snapshot"]["evidence"][1]["evidence_id"] = "EVD-FOREIGN"
        with self.assertRaises(ValueError):
            validate_live_payload(payload, self.args[2], {"BASELINE": "EVD-0000000000000000", "FAULT": "EVD-0000000000000001", "REFRESH": "EVD-0000000000000002"})

    def test_synthetic_core_rejected_as_live_s3(self):
        with self.assertRaises(ValueError):
            validate_live_payload({"classification": "SYNTHETIC_CANONICAL_RUN",
                                   "production_authorized": False,
                                   "core": {"run": {"run_id": self.args[2]}}}, self.args[2])

    def test_missing_production_guard_rejected(self):
        with self.assertRaises(ValueError):
            validate_live_payload({"run_id": self.args[2]}, self.args[2])

    def test_loopback_same_origin(self):
        validate_target(*self.args)

    def test_foreign_origin_rejected(self):
        args = list(self.args)
        args[1] = "http://127.0.0.1:18081/api/runs"
        with self.assertRaises(ValueError):
            validate_target(*args)

    def test_external_host_rejected(self):
        args = list(self.args)
        args[0] = "https://example.com/operator"
        with self.assertRaises(ValueError):
            validate_target(*args)

    def test_invalid_run_rejected(self):
        args = list(self.args)
        args[2] = "RUN-TEST"
        with self.assertRaises(ValueError):
            validate_target(*args)

    def test_invalid_sha_rejected(self):
        args = list(self.args)
        args[3] = "not-a-commit"
        with self.assertRaises(ValueError):
            validate_target(*args)


if __name__ == "__main__":
    unittest.main()
