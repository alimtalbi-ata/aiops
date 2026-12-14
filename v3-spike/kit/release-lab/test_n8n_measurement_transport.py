"""Fixed Run relay and real disposable vCenter proxy, with simulated Core."""
from http.client import HTTPConnection
import json
from pathlib import Path
import unittest
from unittest.mock import patch, call

from n8n_measurement_import_preflight import canonical_core_readback

RUN = "RUN-0123456789ABCDEF"
TOKEN = "a" * 64
PATH = "/api/noc/runs/" + RUN + "/n8n-admission"
HEADERS = {"Authorization": "Bearer " + TOKEN}
ADMISSION = {
    "classification": "V3_N8N_CANONICAL_MEASURED_HANDOFF_ONLY",
    "run_id": RUN, "incident_id": "INC-N8N-LAB-VCENTER_API_DOWN-INSTALLED1",
    "scenario_id": "N8N-SYNTHETIC-INTAKE", "family": "VCENTER_API_DOWN",
    "source": "n8n-lab", "mode": "DEMO", "core_status": "CREATED", "version": 1,
    "synthetic": True, "admission": "WAITING_FOR_MEASURED_ADAPTER",
    "root_cause": "UNKNOWN", "target_node_id": None, "evidence_ids": [],
    "operational_decision": "DENY", "action_authorized": False,
    "execution_submitted": False, "tenant_acl_qualified": False,
    "production_authorized": False,
}


def request(port, path, *, method="GET", headers=HEADERS):
    conn = HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        conn.request(method, path, headers=headers)
        response = conn.getresponse()
        return response.status, response.read()
    finally:
        conn.close()


class MeasurementTransportTests(unittest.TestCase):
    def setUp(self):
        mocked = patch("n8n_measurement_import_preflight.HTTPConnection")
        self.connect = mocked.start()
        self.addCleanup(mocked.stop)
        self.core = self.connect.return_value
        self.response = self.core.getresponse.return_value
        self.response.status = 200
        self.response.read.return_value = json.dumps(ADMISSION).encode()

    def test_exact_get_only(self):
        with canonical_core_readback(RUN, TOKEN) as port:
            self.assertEqual(request(port, PATH)[0], 200)
        self.connect.assert_called_once_with("core", 810, timeout=4)
        self.core.request.assert_called_once_with("GET", PATH, headers=HEADERS)

    def test_foreign_request_is_not_forwarded(self):
        with canonical_core_readback(RUN, TOKEN) as port:
            self.assertEqual(request(port, PATH + "?other=1")[0], 403)
            self.assertEqual(request(port, PATH, headers={})[0], 403)
            self.assertEqual(request(port, PATH, method="POST")[0], 501)
        self.connect.assert_not_called()

    def test_redirect_and_oversize_do_not_pass(self):
        with canonical_core_readback(RUN, TOKEN) as port:
            self.response.status = 302
            self.assertEqual(request(port, PATH)[0], 502)
            self.response.status = 200
            self.response.read.return_value = b"x" * 65537
            self.assertEqual(request(port, PATH)[0], 502)
        self.assertEqual(self.connect.call_count, 2)

    def test_real_measure_only_with_fixed_mock_core(self):
        import sys
        from importlib import import_module

        source = Path(__file__).resolve().parents[2] / "vertical"
        sys.path.insert(0, str(source))
        try:
            measure = import_module("n8n_measured_handoff").measure_only
            with canonical_core_readback(RUN, TOKEN) as port:
                receipt = measure(port, TOKEN, RUN)
        finally:
            sys.path.remove(str(source))
        self.assertEqual(receipt["run_id"], RUN)
        self.assertGreater(receipt["baseline_successes"], 0)
        self.assertEqual((receipt["fault_successes"], receipt["remeasurement_successes"]), (0, 0))
        self.assertFalse(receipt["live_freshness_attested"])
        self.assertFalse(receipt["persisted_evidence"])
        self.assertEqual(receipt["operational_decision"], "DENY")
        self.assertTrue(all(c == call("GET", PATH, headers=HEADERS) for c in self.core.request.call_args_list))
