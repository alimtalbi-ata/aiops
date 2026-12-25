"""Focused three-phase source-only readback tests with original simulator receipt."""
import unittest
from observed_enterprise_source_verification import verify_enterprise_source_packets
from observed_receiver_preflight import prepare_receiver_batch_from_play
from storage_play_publication import prepare_observed_evidence_handoff
from test_storage_play_binding import BindingTests

TENANT = "tenant-lab"
RUN = "RUN-2222222222222222"


class Reader:
    def __init__(self, receipt, scenario_id, *, tamper=False, deny=False):
        self.plan = prepare_receiver_batch_from_play(receipt, scenario_id, TENANT, RUN)
        self.drafts = prepare_observed_evidence_handoff(receipt, scenario_id)["evidence_requests"]
        self.tamper = tamper
        self.deny = deny
        self.calls = []
    def authorize(self, tenant_id, core_run_id):
        return {"tenant_id": tenant_id, "core_run_id": core_run_id,
                "authorized": not self.deny}
    def read_source(self, tenant_id, core_run_id, external_id):
        import base64
        self.calls.append(external_id)
        row = next(row for row in self.drafts if row["external_id"] == external_id)
        original = base64.b64decode(row["payload"]["source_packet_base64"], validate=True)
        return {"tenant_id": tenant_id, "core_run_id": core_run_id,
                "external_id": external_id,
                "source_sha256": row["payload"]["input_sha256"],
                "source_bytes": b"tampered" if self.tamper else original}


class SourceReadbackTests(unittest.TestCase):
    def setUp(self):
        fixture = BindingTests()
        fixture.setUp()
        self.receipt = fixture.receipt
        self.scenario_id = self.receipt["scenario_id"]

    def test_three_phase_source_only_no_writes(self):
        adapter = Reader(self.receipt, self.scenario_id)
        result = verify_enterprise_source_packets(
            self.receipt, self.scenario_id, TENANT, RUN, adapter=adapter)
        self.assertEqual(result["matched_count"], 3)
        self.assertEqual(len(adapter.calls), 3)
        self.assertEqual(result["write_attempts"], 0)
        self.assertFalse(result["full_provenance_envelope_verified"])
        self.assertFalse(result["production_authorized"])

    def test_exchange_bridge_reconciles_source_only_without_writes(self):
        from observed_enterprise_exchange import reconcile_observed_sources_read_only
        adapter = Reader(self.receipt, self.scenario_id)
        result = reconcile_observed_sources_read_only(
            self.receipt, self.scenario_id, TENANT, RUN, adapter=adapter)
        self.assertEqual(result["matched_count"], 3)
        self.assertEqual(result["write_attempts"], 0)
        self.assertFalse(result["full_provenance_envelope_verified"])
        self.assertFalse(result["authenticated_server_readback_qualified"])

    def test_exchange_bridge_rejects_tampered_source(self):
        from observed_enterprise_exchange import (
            UnknownPublicationOutcome, reconcile_observed_sources_read_only)
        adapter = Reader(self.receipt, self.scenario_id, tamper=True)
        with self.assertRaises(UnknownPublicationOutcome):
            reconcile_observed_sources_read_only(
                self.receipt, self.scenario_id, TENANT, RUN, adapter=adapter)

    def test_tampered_packet_fails_closed(self):
        adapter = Reader(self.receipt, self.scenario_id, tamper=True)
        with self.assertRaisesRegex(ValueError, "mismatch"):
            verify_enterprise_source_packets(
                self.receipt, self.scenario_id, TENANT, RUN, adapter=adapter)

    def test_mismatched_original_phase_identity_prevents_read(self):
        from unittest.mock import patch
        import observed_enterprise_source_verification as verification
        adapter = Reader(self.receipt, self.scenario_id)
        original = verification.prepare_observed_evidence_handoff
        def tampered_handoff(receipt, scenario_id):
            result = original(receipt, scenario_id)
            result["evidence_requests"][0]["external_id"] = "FOREIGN"
            return result
        with patch.object(verification, "prepare_observed_evidence_handoff",
                          side_effect=tampered_handoff):
            with self.assertRaisesRegex(ValueError, "identity mismatch"):
                verify_enterprise_source_packets(
                    self.receipt, self.scenario_id, TENANT, RUN, adapter=adapter)
        self.assertEqual(adapter.calls, [])

    def test_denied_scope_prevents_read(self):
        adapter = Reader(self.receipt, self.scenario_id, deny=True)
        with self.assertRaisesRegex(ValueError, "authorization denied"):
            verify_enterprise_source_packets(
                self.receipt, self.scenario_id, TENANT, RUN, adapter=adapter)
        self.assertEqual(adapter.calls, [])


if __name__ == "__main__":
    unittest.main()
