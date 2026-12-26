import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "kit" / "release-lab"))
from full_enterprise_failure_summary import failure_summary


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

    def attempts(self, invocations):
        case = {"review": {"assessment": {"invocations": invocations}},
                "admission_diagnostics": {"invocation_attempts": "private",
                                          "assessment_state": "UNKNOWN",
                                          "invocation_statuses": ["VALIDATED", "UNAVAILABLE_OR_INVALID"]}}
        result = failure_summary({"cases": [case]})
        self.assertIs(result["production_authorized"], False)
        self.assertNotIn("private", repr(result))
        diagnostics = result["cases"][0]["admission_diagnostics"]
        self.assertEqual(diagnostics["assessment_state"], "UNKNOWN")
        self.assertEqual(diagnostics["invocation_statuses"], ["VALIDATED", "UNAVAILABLE_OR_INVALID"])
        return diagnostics.get("invocation_attempts")

    def test_ordered_attempts_from_receipts_only(self):
        for analyst in (0, 1):
            for critic in (0, 1):
                expected = [dict(role=role, request_count=1 + retries, retry_count=retries)
                            for role, retries in (("ANALYST", analyst), ("CRITIC", critic))]
                calls = [dict(row, prompt_version="E33_V4", response="private") for row in expected]
                self.assertEqual(self.attempts(calls), expected)
                self.assertEqual(self.attempts(calls[:1]), expected[:1])

    def test_incomplete_or_invalid_attempts_omit_whole_sequence(self):
        a = dict(role="ANALYST", prompt_version="E33_V4", request_count=1, retry_count=0)
        c = dict(a, role="CRITIC")
        for calls in (None, [], [c], [a, a], [c, a], [a, c, c], [a, None], [a, {}]):
            with self.subTest(calls=calls):
                self.assertIsNone(self.attempts(calls))
        for change in (dict(prompt_version="E33_V3"), dict(role="private"),
                       dict(request_count=True), dict(retry_count=False), dict(request_count=1.0),
                       dict(retry_count="0"), dict(retry_count=1), dict(request_count=2),
                       dict(request_count=3, retry_count=2), dict(request_count=0, retry_count=-1)):
            with self.subTest(change=change):
                self.assertIsNone(self.attempts([a, dict(c, **change)]))

    def test_legacy_report(self):
        result = failure_summary({"cases": [{"incident_type": "NAS_PROTOCOL_UNAVAILABLE"}]})
        self.assertEqual(result["cases"][0]["admission_diagnostics"], {})


if __name__ == "__main__":
    unittest.main()
