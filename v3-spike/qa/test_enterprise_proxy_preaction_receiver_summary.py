import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "kit" / "release-lab"))
from full_enterprise_campaign_execute import failure_summary


class ReceiverSummaryTests(unittest.TestCase):
    def summarize(self, diagnostics):
        return failure_summary({"cases": [{"incident_type": "VCENTER_API_DOWN",
            "admission_diagnostics": diagnostics, "response": "private token"}],
            "production_authorized": True})

    def test_known_diagnostics(self):
        diagnostics = {"invocation_statuses": ["VALIDATED", "UNAVAILABLE_OR_INVALID"],
                       "invocation_rejection_codes": [None, "TRANSPORT_OR_ENVELOPE_INVALID"]}
        result = self.summarize(diagnostics)
        self.assertEqual(result["cases"][0]["admission_diagnostics"], diagnostics)
        self.assertIs(result["production_authorized"], False)
        self.assertNotIn("private token", repr(result))

    def test_unknown_diagnostics(self):
        result = self.summarize({"invocation_statuses": ["secret"],
                                 "invocation_rejection_codes": ["secret"],
                                 "validated_count": True, "response": "secret"})
        self.assertEqual(result["cases"][0]["admission_diagnostics"], {})
        self.assertNotIn("secret", repr(result))

    def test_excess_invocations(self):
        result = self.summarize({"invocation_statuses": ["VALIDATED"] * 3,
                                 "invocation_rejection_codes": [None] * 3})
        self.assertEqual(result["cases"][0]["admission_diagnostics"], {})

    def test_legacy_report(self):
        result = failure_summary({"cases": [{"incident_type": "NAS_PROTOCOL_UNAVAILABLE"}]})
        self.assertEqual(result["cases"][0]["admission_diagnostics"], {})


if __name__ == "__main__":
    unittest.main()
