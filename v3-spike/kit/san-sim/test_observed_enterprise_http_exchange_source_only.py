"""Three-phase ONTAP HTTP-double test: original bytes, not forged provenance."""
import base64
import hashlib
import io
import json
import unittest
from urllib.parse import unquote

from observed_enterprise_http_adapter import EnterpriseObservedHTTPAdapter
from observed_enterprise_exchange import (publish_observed_sources_once,
                                          reconcile_observed_sources_read_only)
from observed_receiver_preflight import prepare_receiver_batch_from_play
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


class ThreePhaseHTTPTests(unittest.TestCase):
    def test_submit_once_then_reconcile_after_restart_without_writes(self):
        fixture = BindingTests()
        fixture.setUp()
        receipt = fixture.receipt
        scenario = receipt["scenario_id"]
        handoff = prepare_observed_evidence_handoff(receipt, scenario)
        plan = prepare_receiver_batch_from_play(receipt, scenario, TENANT, RUN)
        stored = {}
        methods = []

        def transport(req, timeout):
            methods.append(req.get_method())
            if req.get_method() == "POST":
                body = json.loads(req.data)
                self.assertEqual(body["tenant_id"], TENANT)
                self.assertEqual(body["run_id"], RUN)
                raw = base64.b64decode(body["source_base64"], validate=True)
                self.assertEqual(hashlib.sha256(raw).hexdigest(), body["source_sha256"])
                stored[body["external_id"]] = body
                return Response({"evidence_id": "EVD-" + str(len(stored)),
                                 "inserted": True})
            external_id = unquote(req.full_url.rsplit("/", 1)[-1])
            row = stored[external_id]
            return Response({"tenant_id": TENANT, "run_id": RUN,
                             "external_id": external_id,
                             "source_base64": row["source_base64"],
                             "source_sha256": row["source_sha256"],
                             "evidence_id": "EVD-1"})

        def adapter():
            return EnterpriseObservedHTTPAdapter(
                base_url="https://enterprise.example.test",
                bearer_token="fixture-token",
                authorization={"tenant_id": TENANT, "core_run_id": RUN,
                               "authorized": True},
                transport=transport)

        publication = publish_observed_sources_once(
            receipt, scenario, TENANT, RUN, adapter=adapter())
        self.assertEqual(publication["packet_count"], 3)
        self.assertFalse(publication["full_provenance_envelope_verified"])
        self.assertEqual(publication["source_readback"]["matched_count"], 3)
        self.assertEqual(methods, ["POST"] * 3 + ["GET"] * 3)
        self.assertEqual(len(stored), 3)
        result = reconcile_observed_sources_read_only(
            receipt, scenario, TENANT, RUN, adapter=adapter())
        self.assertEqual(result["matched_count"], 3)
        self.assertEqual(result["write_attempts"], 0)
        self.assertFalse(result["full_provenance_envelope_verified"])
        self.assertEqual(methods, ["POST"] * 3 + ["GET"] * 6)
        restarted = reconcile_observed_sources_read_only(
            receipt, scenario, TENANT, RUN, adapter=adapter())
        self.assertEqual(restarted["matched_count"], 3)
        self.assertFalse(restarted["authenticated_server_readback_qualified"])
        self.assertEqual(methods, ["POST"] * 3 + ["GET"] * 9)


    def test_partial_publication_failure_never_retries_or_reads(self):
        from observed_enterprise_exchange import UnknownPublicationOutcome
        fixture = BindingTests()
        fixture.setUp()
        receipt = fixture.receipt
        scenario = receipt["scenario_id"]
        calls = []

        def transport(req, timeout):
            calls.append(req.get_method())
            if len(calls) == 2:
                raise TimeoutError("ambiguous second POST")
            return Response({"evidence_id": "EVD-1", "inserted": True})

        adapter = EnterpriseObservedHTTPAdapter(
            base_url="https://enterprise.example.test",
            bearer_token="fixture-token",
            authorization={"tenant_id": TENANT, "core_run_id": RUN,
                           "authorized": True},
            transport=transport)
        with self.assertRaises(UnknownPublicationOutcome):
            publish_observed_sources_once(
                receipt, scenario, TENANT, RUN, adapter=adapter)
        self.assertEqual(calls, ["POST", "POST"])

    def test_ack_scope_mismatch_prevents_next_packet(self):
        from observed_enterprise_exchange import UnknownPublicationOutcome
        fixture = BindingTests()
        fixture.setUp()
        receipt = fixture.receipt
        scenario = receipt["scenario_id"]
        calls = []

        def transport(req, timeout):
            calls.append(req.get_method())
            return Response({"evidence_id": "EVD-1", "inserted": True})

        class ForeignAckAdapter(EnterpriseObservedHTTPAdapter):
            def submit(self, tenant_id, core_run_id, idempotency_key, draft):
                ack = super().submit(tenant_id, core_run_id, idempotency_key, draft)
                ack["tenant_id"] = "foreign"
                return ack

        adapter = ForeignAckAdapter(
            base_url="https://enterprise.example.test",
            bearer_token="fixture-token",
            authorization={"tenant_id": TENANT, "core_run_id": RUN,
                           "authorized": True},
            transport=transport)
        with self.assertRaises(UnknownPublicationOutcome):
            publish_observed_sources_once(
                receipt, scenario, TENANT, RUN, adapter=adapter)
        self.assertEqual(calls, ["POST"])


    def test_tampered_readback_abstains_without_republishing(self):
        from observed_enterprise_exchange import UnknownPublicationOutcome
        fixture = BindingTests()
        fixture.setUp()
        receipt = fixture.receipt
        scenario = receipt["scenario_id"]
        calls = []
        stored = {}

        def transport(req, timeout):
            calls.append(req.get_method())
            if req.get_method() == "POST":
                body = json.loads(req.data)
                stored[body["external_id"]] = body
                return Response({"evidence_id": "EVD-1", "inserted": True})
            external_id = unquote(req.full_url.rsplit("/", 1)[-1])
            row = stored[external_id]
            return Response({"tenant_id": TENANT, "run_id": RUN,
                             "external_id": external_id,
                             "source_base64": base64.b64encode(b"tampered").decode(),
                             "source_sha256": row["source_sha256"]})

        adapter = EnterpriseObservedHTTPAdapter(
            base_url="https://enterprise.example.test",
            bearer_token="fixture-token",
            authorization={"tenant_id": TENANT, "core_run_id": RUN,
                           "authorized": True},
            transport=transport)
        with self.assertRaises(UnknownPublicationOutcome):
            publish_observed_sources_once(
                receipt, scenario, TENANT, RUN, adapter=adapter)
        self.assertEqual(calls, ["POST"] * 3 + ["GET"])
        with self.assertRaises(UnknownPublicationOutcome):
            reconcile_observed_sources_read_only(
                receipt, scenario, TENANT, RUN, adapter=adapter)
        self.assertEqual(calls, ["POST"] * 3 + ["GET"] * 2)


    def test_enterprise_admission_denial_stops_without_retry(self):
        from urllib.error import HTTPError
        from observed_enterprise_exchange import UnknownPublicationOutcome
        fixture = BindingTests()
        fixture.setUp()
        receipt = fixture.receipt
        scenario = receipt["scenario_id"]
        calls = []

        def transport(req, timeout):
            calls.append(req.get_method())
            raise HTTPError(req.full_url, 403, "tenant denied", {}, None)

        adapter = EnterpriseObservedHTTPAdapter(
            base_url="https://enterprise.example.test",
            bearer_token="fixture-token",
            authorization={"tenant_id": TENANT, "core_run_id": RUN,
                           "authorized": True},
            transport=transport)
        with self.assertRaises(UnknownPublicationOutcome):
            publish_observed_sources_once(
                receipt, scenario, TENANT, RUN, adapter=adapter)
        self.assertEqual(calls, ["POST"])


    def test_play_mutation_during_http_exchange_never_reports_success(self):
        from observed_enterprise_exchange import UnknownPublicationOutcome
        fixture = BindingTests()
        fixture.setUp()
        receipt = fixture.receipt
        scenario = receipt["scenario_id"]
        calls = []
        stored = {}

        def transport(req, timeout):
            calls.append(req.get_method())
            if req.get_method() == "POST":
                body = json.loads(req.data)
                stored[body["external_id"]] = body
                return Response({"evidence_id": "EVD-1", "inserted": True})
            external_id = unquote(req.full_url.rsplit("/", 1)[-1])
            row = stored[external_id]
            if calls.count("GET") == 3:
                receipt["scenario_id"] = "mutated-during-exchange"
            return Response({"tenant_id": TENANT, "run_id": RUN,
                             "external_id": external_id,
                             "source_base64": row["source_base64"],
                             "source_sha256": row["source_sha256"]})

        adapter = EnterpriseObservedHTTPAdapter(
            base_url="https://enterprise.example.test",
            bearer_token="fixture-token",
            authorization={"tenant_id": TENANT, "core_run_id": RUN,
                           "authorized": True},
            transport=transport)
        with self.assertRaises(UnknownPublicationOutcome):
            publish_observed_sources_once(
                receipt, scenario, TENANT, RUN, adapter=adapter)
        self.assertEqual(calls, ["POST"] * 3 + ["GET"] * 3)


if __name__ == "__main__":
    unittest.main()
