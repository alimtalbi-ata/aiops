"""Loopback HTTP contract for optional GAMMA Enterprise Evidence readback."""
import http.client
import json
import threading
import unittest

from http_demo import server

RUN = "RUN-ABCDEF0123456789"
PHASES = ("BASELINE", "DEGRADED", "RESTORED")


def valid_result():
    return {
        "schema": "aiops.demo.enterprise-three-phase-readback.v1",
        "source_readback_verified": True,
        "source_to_core_provenance_verified": False,
        "source_evidence_attached_to_core": False,
        "tenant_acl_qualified": False,
        "core_admitted": False,
        "phases": [
            {"phase": phase, "external_id": "sim:" + phase,
             "evidence_id": "EVD-" + phase,
             "source_sha256": f"{i + 1:064x}"}
            for i, phase in enumerate(PHASES)
        ],
    }


class ReadbackHttpTests(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.result = valid_result()
        def reader(request, run):
            self.calls.append(run)
            return self.result
        self.http = server(ontap_enterprise_reader=reader)
        self.thread = threading.Thread(target=self.http.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.http.shutdown()
        self.thread.join(timeout=5)
        self.http.server_close()

    def get(self, path, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.http.server_port, timeout=3)
        conn.request("GET", path, headers={"Host": f"127.0.0.1:{self.http.server_port}", **(headers or {})})
        response = conn.getresponse()
        status, body = response.status, response.read()
        conn.close()
        try:
            return status, json.loads(body)
        except (ValueError, UnicodeDecodeError):
            return status, body

    def test_authorized_host_callback_and_no_browser_token(self):
        self.result["bearer_token"] = "SECRET-NEVER-EXPOSE"
        self.result["phases"][0]["internal_session"] = "SECRET-SESSION"
        status, body = self.get("/api/v1/demo/ontap-enterprise-evidence?run_id=" + RUN)
        self.assertEqual(status, 200)
        self.assertEqual(self.calls, [RUN])
        self.assertEqual(body["phases"], valid_result()["phases"])
        self.assertNotIn("SECRET", json.dumps(body))
        self.assertNotIn("bearer", json.dumps(body).lower())

    def test_invalid_run_and_foreign_origin_never_call_reader(self):
        self.assertEqual(self.get("/api/v1/demo/ontap-enterprise-evidence?run_id=bad")[0], 404)
        self.assertEqual(self.get("/api/v1/demo/ontap-enterprise-evidence?run_id=" + RUN,
                                  {"Origin": "https://foreign.example"})[0], 404)
        self.assertEqual(self.calls, [])

    def test_duplicate_digest_rejected_at_http_boundary(self):
        self.result["phases"][2]["source_sha256"] = self.result["phases"][0]["source_sha256"]
        status, body = self.get("/api/v1/demo/ontap-enterprise-evidence?run_id=" + RUN)
        self.assertEqual(status, 404)
        self.assertEqual(body["error"], "ONTAP_EVIDENCE_UNAVAILABLE")

    def test_operator_page_mount_is_explicitly_opt_in(self):
        status, page = self.get("/")
        self.assertEqual(status, 200)
        self.assertIsInstance(page, bytes)
        self.assertEqual(page.count(b'/api/v1/demo/ontap-operator.js'), 1)
        self.assertIn(b'window.readGammaOntapEnterpriseEvidence', page)
        self.assertIn(b'window.readGammaOntapObservations', page)
        self.http.ontap_enterprise_reader = None
        status, page = self.get("/")
        self.assertEqual(status, 200)
        self.assertNotIn(b'/api/v1/demo/ontap-operator.js', page)
        self.assertNotIn(b'window.readGammaOntapEnterpriseEvidence', page)

    def test_optional_operator_asset_served_only_with_trusted_reader(self):
        status, _ = self.get("/api/v1/demo/ontap-operator.js")
        self.assertEqual(status, 200)
        self.http.ontap_enterprise_reader = None
        status, body = self.get("/api/v1/demo/ontap-operator.js")
        self.assertEqual(status, 404)
        self.assertEqual(body["error"], "ONTAP_UI_UNAVAILABLE")

    def test_optional_operator_asset_rejects_foreign_origin(self):
        status, body = self.get("/api/v1/demo/ontap-operator.js",
                                {"Origin": "https://foreign.example"})
        self.assertEqual(status, 404)
        self.assertEqual(body["error"], "ONTAP_UI_UNAVAILABLE")

    def test_missing_reader_disabled_by_default(self):
        self.http.ontap_enterprise_reader = None
        self.assertEqual(self.get("/api/v1/demo/ontap-enterprise-evidence?run_id=" + RUN)[0], 404)


if __name__ == "__main__":
    unittest.main()
