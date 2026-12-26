import unittest
from enterprise_proxy_campaign_diagnostics import failure_details, invocation_statuses, invocation_rejection_codes


class HTTPRejection(ValueError):
    def __init__(self, status):
        self.status = status
        super().__init__("private body and token")


class DiagnosticsTests(unittest.TestCase):
    def test_bounded_status_only(self):
        for status in (100, 401, 403, 409, 422, 500, 599):
            with self.subTest(status=status):
                self.assertEqual(failure_details(HTTPRejection(status), HTTPRejection),
                                 {"result": "REFUSED_OR_FAILED", "error_type": "HTTPRejection", "http_status": status})

    def test_invalid_status_omitted(self):
        for status in (True, 99, 600, "403", None, 403.0):
            with self.subTest(status=status):
                self.assertEqual(failure_details(HTTPRejection(status), HTTPRejection),
                                 {"result": "REFUSED_OR_FAILED", "error_type": "HTTPRejection"})

    def test_non_http_error_never_exports_status_or_message(self):
        exc = ValueError("private token")
        exc.status = 403
        self.assertEqual(failure_details(exc, HTTPRejection),
                         {"result": "REFUSED_OR_FAILED", "error_type": "ValueError"})


class WorkflowFailureError(Exception):
    pass


class ActivityError(Exception):
    pass


class TemporalDiagnosticsTests(unittest.TestCase):
    def test_nested_failure_without_private_payload(self):
        outer = WorkflowFailureError("secret")
        activity = ActivityError("secret")
        outer.cause = activity
        activity.__cause__ = HTTPRejection(409)
        self.assertEqual(failure_details(outer, HTTPRejection)["temporal_failure_chain"],
                         [{"type": "WorkflowFailureError"}, {"type": "ActivityError"},
                          {"type": "OTHER", "http_status": 409}])

    def test_cycle_and_depth_bound(self):
        outer = WorkflowFailureError()
        outer.cause = outer
        self.assertEqual(len(failure_details(outer, HTTPRejection)["temporal_failure_chain"]), 1)
        current = outer
        for _ in range(12):
            current.cause = ActivityError()
            current = current.cause
        self.assertEqual(len(failure_details(outer, HTTPRejection)["temporal_failure_chain"]), 8)


class InvocationDiagnosticsTests(unittest.TestCase):
    def test_invocation_statuses_preserve_order(self):
        statuses = ["VALIDATED", "FAILED", "REJECTED", "INVALID", "TIMEOUT",
                    "RECEIVED", "UNAVAILABLE_OR_INVALID"]
        self.assertEqual(invocation_statuses([{"status": s} for s in statuses]), statuses)

    def test_invocation_statuses_redact_unknown_and_payload(self):
        self.assertEqual(invocation_statuses([
            {"status": "private token", "response": "secret"},
            {"status": "VALIDATED", "response": "secret"},
            {"status": None},
        ]), ["OTHER", "VALIDATED", "OTHER"])

    def test_invocation_statuses_empty(self):
        self.assertEqual(invocation_statuses([]), [])


class RejectionDiagnosticsTests(unittest.TestCase):
    def test_rejection_codes_preserve_order(self):
        codes = ["TRANSPORT_OR_ENVELOPE_INVALID", "SCHEMA_FIELDS_INVALID",
                 "ABSTAIN_WITH_SELECTION", "CANDIDATE_OR_CITATION_TYPE_INVALID",
                 "CITATION_SET_MISMATCH", "ANALYST_VERDICT_INVALID",
                 "CRITIC_SELECTION_OR_VERDICT_INVALID"]
        self.assertEqual(invocation_rejection_codes(
            [{"rejection_code": code} for code in codes]), codes)

    def test_rejection_codes_redact_unknown_and_payload(self):
        self.assertEqual(invocation_rejection_codes([
            {"rejection_code": "private token", "response": "secret"},
            {"rejection_code": "SCHEMA_FIELDS_INVALID", "response": "secret"},
            {}, {"rejection_code": None}, {"rejection_code": 403},
        ]), ["OTHER", "SCHEMA_FIELDS_INVALID", None, None, "OTHER"])

    def test_rejection_codes_empty(self):
        self.assertEqual(invocation_rejection_codes([]), [])


if __name__ == "__main__":
    unittest.main()
