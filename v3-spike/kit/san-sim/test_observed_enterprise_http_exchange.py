"""Legacy full-envelope reconciliation must reject source-only HTTP readback."""
import base64
import io
import json
import unittest

from observed_enterprise_http_adapter import EnterpriseObservedHTTPAdapter
from observed_enterprise_exchange import (
    UnknownPublicationOutcome, reconcile_observed_read_only)
from storage_play_publication import prepare_observed_evidence_handoff
from test_storage_play_binding import BindingTests

TENANT = "tenant-lab"
RUN = "RUN-2222222222222222"


class Response:
    status = 200

    def __init__(self, value):
        self.body = io.BytesIO(json.dumps(value).encode())

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self, n):
        return self.body.read(n)


class LegacyEnvelopeBoundaryTests(unittest.TestCase):
    def test_source_only_get_cannot_satisfy_full_envelope_reconciliation(self):
        fixture = BindingTests()
        fixture.setUp()
        receipt = fixture.receipt
        scenario = receipt["scenario_id"]
        draft = prepare_observed_evidence_handoff(
            receipt, scenario)["evidence_requests"][0]
        requests = []

        def transport(req, timeout):
            requests.append(req.get_method())
            return Response({
                "tenant_id": TENANT, "run_id": RUN,
                "external_id": draft["external_id"],
                "source_base64": draft["payload"]["source_packet_base64"],
                "source_sha256": draft["payload"]["input_sha256"],
                "evidence_id": "EVD-1"})

        adapter = EnterpriseObservedHTTPAdapter(
            base_url="https://enterprise.example.test",
            bearer_token="fixture-token",
            authorization={"tenant_id": TENANT, "core_run_id": RUN,
                           "authorized": True},
            transport=transport)
        with self.assertRaises(UnknownPublicationOutcome):
            reconcile_observed_read_only(
                receipt, scenario, TENANT, RUN, adapter=adapter)
        self.assertEqual(requests, ["GET"])


if __name__ == "__main__":
    unittest.main()
