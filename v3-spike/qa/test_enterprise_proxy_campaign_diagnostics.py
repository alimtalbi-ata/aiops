import unittest
from enterprise_proxy_campaign_diagnostics import failure_details, invocation_statuses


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


if __name__ == "__main__":
    unittest.main()
