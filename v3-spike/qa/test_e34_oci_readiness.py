"""Focused tests for disposable E34 measured readback, not installed OCI."""
import unittest
from copy import deepcopy
from e34_oci_readiness import assess, probe
from email.message import Message

RID = "RUN-0123456789ABCDEF"


def sample():
    media = [
        {"key": "products/1/" + name, "status": 200, "sha256": str(i) * 64, "bytes": 100}
        for i, name in enumerate(("image.png", "description.txt", "demo.mp4"), 1)
    ]
    return {
        "classification": "E34_INDEPENDENT_SAMPLE_LAB", "result": "PASS",
        "production_authorized": False, "operational_decision": "DENY",
        "before": media, "after": deepcopy(media),
        "snapshot": {
            "run": {"run_id": RID},
            "evidence": [
                {"run_id": RID, "observation_role": role,
                 "evidence_id": "EVD-" + str(i) * 16}
                for i, role in enumerate(("BASELINE", "FAULT", "REFRESH"), 1)
            ],
            "observations": {"FAULT": {
                "s3": {"scenario_id": "NOVASHOP_S3_DOWN", "triggered": True},
                "media": [{"status": 503, "key": row["key"]} for row in media],
            }},
        },
    }


class ReadinessTest(unittest.TestCase):
    def test_valid_readback_is_not_oci_installation_proof(self):
        result = assess(sample(), RID)
        self.assertEqual(result["readiness"], "E34_LIVE_READBACK_VERIFIED")
        self.assertFalse(result["oci_installation_verified"])
        self.assertFalse(result["worker_temporal_verified"])

    def test_foreign_run_rejected(self):
        bad = sample()
        bad["snapshot"]["run"]["run_id"] = "RUN-FFFFFFFFFFFFFFFF"
        with self.assertRaises(ValueError):
            assess(bad, RID)

    def test_duplicate_evidence_rejected(self):
        bad = sample()
        bad["snapshot"]["evidence"][1]["evidence_id"] = bad["snapshot"]["evidence"][0]["evidence_id"]
        with self.assertRaises(ValueError):
            assess(bad, RID)

    def test_missing_fault_rejected(self):
        bad = sample()
        bad["snapshot"]["observations"]["FAULT"]["s3"]["triggered"] = False
        with self.assertRaises(ValueError):
            assess(bad, RID)

    def test_false_media_restoration_rejected(self):
        bad = sample()
        bad["after"][0]["status"] = 503
        with self.assertRaises(ValueError):
            assess(bad, RID)

    def test_reordered_media_accepted(self):
        report = sample()
        report["after"].reverse()
        self.assertEqual(assess(report, RID)["readiness"], "E34_LIVE_READBACK_VERIFIED")

    def test_duplicate_or_foreign_object_in_any_phase_rejected(self):
        for phase in ("before", "fault", "after"):
            for key in ("products/1/image.png", "products/2/demo.mp4", None):
                with self.subTest(phase=phase, key=key):
                    report = sample()
                    rows = (report["snapshot"]["observations"]["FAULT"]["media"]
                            if phase == "fault" else report[phase])
                    rows[2]["key"] = key
                    with self.assertRaisesRegex(ValueError, "media identity"):
                        assess(report, RID)

    def test_changed_content_despite_http_success_rejected(self):
        for field, value in (("sha256", "a" * 64), ("bytes", 101)):
            with self.subTest(field=field):
                report = sample()
                report["after"][0][field] = value
                with self.assertRaisesRegex(ValueError, "differ from baseline"):
                    assess(report, RID)

    def test_invalid_fingerprints_rejected_even_when_equal(self):
        for field, value in (("sha256", None), ("sha256", "bad"), ("bytes", True), ("bytes", 0)):
            with self.subTest(field=field, value=value):
                report = sample()
                for phase in ("before", "after"):
                    report[phase][0][field] = value
                with self.assertRaisesRegex(ValueError, "invalid media fingerprint"):
                    assess(report, RID)

    def test_missing_observations_rejected(self):
        bad = sample()
        bad["snapshot"]["observations"] = None
        with self.assertRaises(ValueError):
            assess(bad, RID)

    def test_nonstring_run_rejected(self):
        with self.assertRaises(ValueError):
            assess(sample(), None)

    def test_redirected_live_response_rejected(self):
        class Response:
            status = 200
            headers = Message()
            headers.add_header("Content-Type", "application/json")
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def geturl(self):
                return "http://127.0.0.1:39123/foreign"
            def read(self, n):
                raise AssertionError("redirected content must not be read")
        def opener(request, timeout):
            self.assertEqual(timeout, 5)
            return Response()
        with self.assertRaisesRegex(ValueError, "endpoint unavailable"):
            probe("http://127.0.0.1:39123", RID, opener)

    def test_nonloopback_origin_rejected_without_network(self):
        def opener(*args, **kwargs):
            raise AssertionError("network must not be contacted")
        with self.assertRaises(ValueError):
            probe("http://core:810", RID, opener)

    def test_installed_gamma_port_rejected_without_network(self):
        def opener(*args, **kwargs):
            raise AssertionError("installed GAMMA must not be contacted by this probe")
        for port in ("18080", "0", "99999"):
            with self.subTest(port=port), self.assertRaisesRegex(ValueError, "measured LAB port"):
                probe("http://127.0.0.1:" + port, RID, opener)

    def test_measured_lab_reads_only_the_measured_route(self):
        import io
        import json
        expected = "http://127.0.0.1:39123/api/v1/e34/measured-run/" + RID
        class Response(io.BytesIO):
            status = 200
            headers = Message()
            headers.add_header("Content-Type", "application/json")
            def geturl(self):
                return expected
        def opener(request, timeout):
            self.assertEqual((request.full_url, request.get_method(), timeout), (expected, "GET", 5))
            return Response(json.dumps(sample()).encode())
        self.assertFalse(probe("http://127.0.0.1:39123", RID, opener)["oci_installation_verified"])

    def test_production_authorization_rejected(self):
        bad = sample()
        bad["production_authorized"] = True
        with self.assertRaises(ValueError):
            assess(bad, RID)


if __name__ == "__main__":
    unittest.main()
