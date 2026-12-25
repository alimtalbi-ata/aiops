"""End-to-end source-play exchange against a deterministic Enterprise HTTP double.

The double is not installed Enterprise; this qualifies the concrete adapter
mapping of three original ONTAP packets, not real server authentication.
"""
import base64
import hashlib
import json
import unittest
from unittest.mock import patch
from observed_enterprise_http_adapter import EnterpriseObservedHTTPAdapter
from observed_enterprise_exchange import publish_observed_once, reconcile_observed_read_only
from storage_play_publication import prepare_observed_evidence_handoff
from test_storage_play_binding import BindingTests

TENANT = "tenant-lab"
RUN = "RUN-2222222222222222"


class Response:
    status = 200
    def __init__(self, value):
        self.value = value
    def __enter__(self):
        return self
    def __exit__(self, *args):
        return False
    def read(self, n):
        return json.dumps(self.value).encode()


class SourcePlayHTTPTests(unittest.TestCase):
    def setUp(self):
        fixture = BindingTests()
        fixture.setUp()
        self.receipt = fixture.receipt
        self.scenario = self.receipt["scenario_id"]

    def adapter(self, source_items=()):
        return EnterpriseObservedHTTPAdapter(base_url="https://enterprise.example",
            bearer_token="fixture-token", source_items=source_items)

    def test_original_three_phase_http_publication_and_restart_read_only(self):
        stored = {}
        methods = []
        def server(req, timeout):
            methods.append(req.get_method())
            if req.get_method() == "POST":
                body = json.loads(req.data)
                self.assertEqual(body["tenant_id"], TENANT)
                self.assertEqual(body["run_id"], RUN)
                raw = base64.b64decode(body["source_base64"], validate=True)
                self.assertEqual(hashlib.sha256(raw).hexdigest(), body["source_sha256"])
                stored[body["external_id"]] = body
                return Response({"evidence_id": "EVD-" + str(len(stored)), "inserted": True})
            external_id = req.full_url.rsplit("/", 1)[-1]
            from urllib.parse import unquote
            external_id = unquote(external_id)
            return Response({"tenant_id": TENANT, "run_id": RUN,
                "external_id": external_id,
                "source_base64": stored[external_id]["source_base64"],
                "source_sha256": stored[external_id]["source_sha256"],
                "evidence_id": "EVD-1"})
        handoff = prepare_observed_evidence_handoff(self.receipt, self.scenario)
        with patch("observed_enterprise_http_adapter.request.urlopen", side_effect=server):
            result = publish_observed_once(self.receipt, self.scenario, TENANT, RUN,
                adapter=self.adapter())
            self.assertEqual(result["packet_count"], 3)
            self.assertEqual(methods, ["POST"] * 3 + ["GET"] * 3)
            self.assertEqual(len(stored), 3)
            restarted = self.adapter(source_items=handoff["evidence_requests"])
            reconciled = reconcile_observed_read_only(self.receipt, self.scenario,
                TENANT, RUN, adapter=restarted)
            self.assertEqual(reconciled["matched_count"], 3)
            self.assertEqual(reconciled["write_attempts"], 0)
            self.assertEqual(methods, ["POST"] * 3 + ["GET"] * 6)

if __name__ == "__main__":
    unittest.main()
