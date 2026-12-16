"""Focused HTTP handler boundary tests for OCI E34 read-only route."""
import json
import types
import unittest
from unittest.mock import patch
from http_demo import Handler

RUN = "RUN-0123456789ABCDEF"
PATH = "/api/v1/e34/oci-live/" + RUN

def report(run=RUN):
    return {"classification": "E34_OCI_LIVE_CORE_EVIDENCE", "run_id": run,
            "production_authorized": False, "operational_decision": "DENY",
            "e34_full_report_verified": False, "worker_temporal_verified": False,
            "core_authenticated": True, "evidence_live_readback": True}

class Request:
    def __init__(self, path, callback):
        self.path = path
        self.server = types.SimpleNamespace(e34_oci_readback=callback)
        self.responses = []
    def reply(self, status, data, mime="application/json"):
        self.responses.append((status, json.loads(data)))

class OCIHttpTests(unittest.TestCase):
    def invoke(self, path=PATH, callback=None):
        request = Request(path, callback)
        Handler.do_GET(request)
        return request.responses[0]
    def test_resolution_memory_still_reachable_without_oci_callback(self):
        request = Request("/api/v1/resolution-memory?run_id=" + RUN, None)
        request.headers = {}
        request.server.server_port = 18080
        request.server.enterprise_clock = object()
        request.server.core_config = (18110, "test", RUN)
        core = {"run": {"run_id": RUN, "mode": "DEMO"}, "production_authorized": False}
        with patch("http_demo.read_run", return_value=core), patch(
                "autonomous_resolution_memory.catalog_for_run", return_value={"run_id": RUN}) as read:
            Handler.do_GET(request)
        self.assertEqual(request.responses, [(200, {"run_id": RUN})])
        read.assert_called_once_with(request.server.enterprise_clock, RUN)

    def test_unwired_denied(self):
        self.assertEqual(self.invoke()[0], 503)
    def test_readonly_report_accepted(self):
        status, data = self.invoke(callback=lambda run: report(run))
        self.assertEqual(status, 200)
        self.assertFalse(data["production_authorized"])
        self.assertFalse(data["worker_temporal_verified"])
    def test_query_and_foreign_run_denied_before_callback(self):
        calls = []
        def callback(run):
            calls.append(run)
            return report(run)
        for path in (PATH + "?debug=1", "/api/v1/e34/oci-live/RUN-FOREIGN"):
            self.assertEqual(self.invoke(path, callback)[0], 503)
        self.assertEqual(calls, [])
    def test_foreign_payload_denied(self):
        self.assertEqual(self.invoke(callback=lambda run: report("RUN-FFFFFFFFFFFFFFFF"))[0], 503)
    def test_production_and_full_pass_claims_denied(self):
        for field, value in (("production_authorized", True),
                             ("operational_decision", "ALLOW"),
                             ("e34_full_report_verified", True),
                             ("classification", "E34_INDEPENDENT_SAMPLE_LAB"),
                             ("worker_temporal_verified", True),
                             ("core_authenticated", False),
                             ("evidence_live_readback", False)):
            with self.subTest(field=field):
                payload = report()
                payload[field] = value
                self.assertEqual(self.invoke(callback=lambda run: payload)[0], 503)
    def test_real_loopback_http_socket(self):
        from http.server import ThreadingHTTPServer
        from threading import Thread
        from urllib.error import HTTPError
        from urllib.request import build_opener, ProxyHandler, Request
        with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as http:
            http.e34_oci_readback = lambda run: report(run)
            thread = Thread(target=http.serve_forever, daemon=True)
            thread.start()
            try:
                opener = build_opener(ProxyHandler({}))
                base = "http://127.0.0.1:%d/api/v1/e34/oci-live/" % http.server_port
                with opener.open(Request(base + RUN), timeout=3) as response:
                    self.assertEqual(response.status, 200)
                    self.assertEqual(json.load(response)["run_id"], RUN)
                with self.assertRaises(HTTPError) as caught:
                    opener.open(Request(base + "RUN-FOREIGN"), timeout=3)
                self.assertEqual(caught.exception.code, 503)
            finally:
                http.shutdown()
                thread.join(3)

    def test_callback_failure_denied(self):
        def fail(run):
            raise RuntimeError("Core unavailable")
        self.assertEqual(self.invoke(callback=fail)[0], 503)

if __name__ == "__main__":
    unittest.main()
