import copy
import unittest
from unittest.mock import patch
from observed_enterprise_exchange import publish_observed_once, reconcile_observed_read_only, UnknownPublicationOutcome
from test_storage_play_binding import BindingTests


class Adapter:
    def __init__(self, *, deny=False, fail_at=None, tamper=False, bad_ack=False):
        self.deny, self.fail_at, self.tamper, self.bad_ack = deny, fail_at, tamper, bad_ack
        self.calls = []
        self.saved = {}
    def authorize(self, tenant_id, core_run_id):
        return {"tenant_id": tenant_id, "core_run_id": core_run_id,
                "authorized": not self.deny}
    def submit(self, tenant_id, core_run_id, key, item):
        self.calls.append(item["external_id"])
        if self.fail_at == len(self.calls):
            raise TimeoutError("unknown write")
        self.saved[item["external_id"]] = copy.deepcopy(item)
        return {"tenant_id": tenant_id, "core_run_id": core_run_id,
                "idempotency_key": key, "external_id": "FOREIGN" if self.bad_ack else item["external_id"],
                "source_sha256": item["payload"]["input_sha256"]}
    def read(self, tenant_id, core_run_id, external_id):
        item = copy.deepcopy(self.saved[external_id])
        if self.tamper:
            item["payload"]["signals"]["active_paths"] = 9
        return item


class ExchangeTests(unittest.TestCase):
    def setUp(self):
        source = BindingTests()
        source.setUp()
        self.receipt = source.receipt
    def execute(self, adapter):
        return publish_observed_once(
            self.receipt, self.receipt["scenario_id"],
            "tenant-lab", "RUN-2222222222222222", adapter=adapter)
    def test_three_one_shot_submissions_and_content_readback(self):
        adapter = Adapter()
        result = self.execute(adapter)
        self.assertEqual(len(adapter.calls), 3)
        self.assertEqual(result["packet_count"], 3)
        self.assertFalse(result["adapter_authentication_independently_qualified"])
        self.assertFalse(result["gamma_readback_qualified"])
    def test_source_mutation_during_authorization_prevents_all_writes(self):
        adapter = Adapter()
        original_authorize = adapter.authorize
        def mutate_during_authorize(tenant_id, core_run_id):
            result = original_authorize(tenant_id, core_run_id)
            self.receipt["phases"][1]["draft"]["evidence_request"]["payload"]["signals"]["active_paths"] = 9
            return result
        adapter.authorize = mutate_during_authorize
        with self.assertRaises(ValueError):
            self.execute(adapter)
        self.assertEqual(adapter.calls, [])

    def test_preflight_handoff_identity_mismatch_prevents_all_writes(self):
        import observed_enterprise_exchange as exchange
        original_prepare = exchange.prepare_observed_evidence_handoff
        def changed_handoff(receipt, scenario_id):
            handoff = original_prepare(receipt, scenario_id)
            handoff["evidence_requests"][0]["external_id"] = "FOREIGN"
            return handoff
        adapter = Adapter()
        with patch.object(exchange, "prepare_observed_evidence_handoff", side_effect=changed_handoff):
            with self.assertRaises(ValueError):
                self.execute(adapter)
        self.assertEqual(adapter.calls, [])

    def test_source_mutation_during_readback_never_reports_success(self):
        adapter = Adapter()
        original_read = adapter.read
        def mutate_during_read(tenant_id, core_run_id, external_id):
            result = original_read(tenant_id, core_run_id, external_id)
            self.receipt["phases"][1]["draft"]["evidence_request"]["payload"]["signals"]["active_paths"] = 9
            return result
        adapter.read = mutate_during_read
        with self.assertRaises(UnknownPublicationOutcome):
            self.execute(adapter)
        self.assertEqual(len(adapter.calls), 3)

    def test_numeric_authorization_is_not_boolean_true(self):
        adapter = Adapter()
        adapter.authorize = lambda tenant_id, core_run_id: {
            "tenant_id": tenant_id, "core_run_id": core_run_id, "authorized": 1}
        with self.assertRaisesRegex(ValueError, "authorization denied"):
            self.execute(adapter)
        self.assertEqual(adapter.calls, [])
        with self.assertRaisesRegex(ValueError, "authorization denied"):
            reconcile_observed_read_only(
                self.receipt, self.receipt["scenario_id"],
                "tenant-lab", "RUN-2222222222222222", adapter=adapter)
        self.assertEqual(adapter.calls, [])

    def test_denied_tenant_causes_zero_writes(self):
        adapter = Adapter(deny=True)
        with self.assertRaises(ValueError):
            self.execute(adapter)
        self.assertEqual(adapter.calls, [])
    def test_timeout_does_not_retry_or_continue(self):
        adapter = Adapter(fail_at=2)
        with self.assertRaises(UnknownPublicationOutcome):
            self.execute(adapter)
        self.assertEqual(len(adapter.calls), 2)
    def test_unverified_acknowledgement_stops_without_retry(self):
        adapter = Adapter(bad_ack=True)
        with self.assertRaises(UnknownPublicationOutcome):
            self.execute(adapter)
        self.assertEqual(len(adapter.calls), 1)
    def test_mutated_independent_readback_rejected(self):
        adapter = Adapter(tamper=True)
        with self.assertRaises(UnknownPublicationOutcome):
            self.execute(adapter)
        self.assertEqual(len(adapter.calls), 3)
    def test_read_only_reconciliation_after_success_has_no_new_writes(self):
        adapter = Adapter()
        self.execute(adapter)
        before = len(adapter.calls)
        result = reconcile_observed_read_only(
            self.receipt, self.receipt["scenario_id"],
            "tenant-lab", "RUN-2222222222222222", adapter=adapter)
        self.assertEqual(result["matched_count"], 3)
        self.assertEqual(result["write_attempts"], 0)
        self.assertEqual(len(adapter.calls), before)
    def test_read_only_reconciliation_after_timeout_stays_unknown(self):
        adapter = Adapter(fail_at=2)
        with self.assertRaises(UnknownPublicationOutcome):
            self.execute(adapter)
        before = len(adapter.calls)
        with self.assertRaises(UnknownPublicationOutcome):
            reconcile_observed_read_only(
                self.receipt, self.receipt["scenario_id"],
                "tenant-lab", "RUN-2222222222222222", adapter=adapter)
        self.assertEqual(len(adapter.calls), before)
    def test_reconciliation_denied_tenant_reads_nothing(self):
        adapter = Adapter(deny=True)
        with self.assertRaises(ValueError):
            reconcile_observed_read_only(
                self.receipt, self.receipt["scenario_id"],
                "tenant-lab", "RUN-2222222222222222", adapter=adapter)
        self.assertEqual(adapter.calls, [])
    def test_invalid_source_causes_zero_writes(self):
        adapter = Adapter()
        self.receipt["phases"][1]["draft"]["evidence_request"]["payload"]["signals"]["active_paths"] = 9
        with self.assertRaises(ValueError):
            self.execute(adapter)
        self.assertEqual(adapter.calls, [])


if __name__ == "__main__":
    unittest.main()
