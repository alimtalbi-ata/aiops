import base64
import copy
import hashlib
import unittest

from observed_receiver_preflight import prepare_receiver_batch, prepare_receiver_batch_from_play


def fixture():
    rows = []
    for revision, phase in enumerate(("BASELINE", "DEGRADED", "RESTORED"), 1):
        packet = ("observed-" + phase).encode()
        rows.append({"phase": phase, "external_id": "RUN-1111111111111111:instance-lab:" + str(revision),
                     "revision": revision, "source": "aiops-storage-sim-lab/v1",
                     "provenance": {"synthetic": True, "scope": "LAB",
                                    "source_contract": "aiops-storage-mock/v1", "profile": "ontap",
                                    "input_sha256": hashlib.sha256(packet).hexdigest(),
                                    "revision": revision,
                                    "sim_run_id": "RUN-1111111111111111",
                                    "simulator_instance": "instance-lab"},
                     "payload": {"schema": "aiops-storage-evidence-draft/v1",
                                 "profile": "ontap", "scenario": "path-loss",
                                 "production_authorized": False,
                                 "physical_io_verified": False,
                                 "revision": revision,
                                 "sim_run_id": "RUN-1111111111111111",
                                 "simulator_instance": "instance-lab",
                                 "source_packet_base64": base64.b64encode(packet).decode(),
                                 "input_sha256": hashlib.sha256(packet).hexdigest()}})
    return {"schema": "aiops.demo.storage-observed-evidence-handoff.v1",
            "classification": "SYNTHETIC_LAB_OBSERVED_DRAFTS",
            "sim_run_id": "RUN-1111111111111111",
            "enterprise_publication_performed": False,
            "production_authorized": False, "evidence_requests": rows}


class PreflightTests(unittest.TestCase):
    def test_real_play_source_is_revalidated_before_receiver_preflight(self):
        import test_storage_play_binding as fixtures
        source = fixtures.BindingTests()
        source.setUp()
        result = prepare_receiver_batch_from_play(
            source.receipt, source.receipt["scenario_id"],
            "tenant-lab", "RUN-2222222222222222")
        self.assertTrue(result["source_play_revalidated"])
        self.assertEqual(result["packet_count"], 3)
        self.assertEqual(len(result["play_receipt_sha256"]), 64)
        self.assertFalse(result["publication_performed"])
        altered = copy.deepcopy(source.receipt)
        altered["phases"][1]["draft"]["evidence_request"]["payload"]["signals"]["active_paths"] = 2
        with self.assertRaises(ValueError):
            prepare_receiver_batch_from_play(
                altered, altered["scenario_id"],
                "tenant-lab", "RUN-2222222222222222")

    def run_preflight(self, value):
        return prepare_receiver_batch(value, "tenant-lab", "RUN-2222222222222222")

    def test_valid_packet_preflight_is_not_publication(self):
        result = self.run_preflight(fixture())
        self.assertEqual(result["packet_count"], 3)
        self.assertEqual(len({x["idempotency_key"] for x in result["observations"]}), 3)
        self.assertFalse(result["publication_performed"])
        self.assertFalse(result["authenticated_readback_qualified"])
        self.assertFalse(result["gamma_readback_qualified"])

    def test_rejects_tamper_missing_scope_and_wrong_identity(self):
        original = fixture()
        for change in (
            lambda x: x["evidence_requests"][0]["payload"].update(
                source_packet_base64=base64.b64encode(b"tampered").decode()),
            lambda x: x["evidence_requests"][1]["provenance"].update(scope="PROD"),
            lambda x: x["evidence_requests"][2].update(phase="BASELINE"),
            lambda x: x["evidence_requests"][2].update(
                external_id=x["evidence_requests"][0]["external_id"]),
            lambda x: x["evidence_requests"][0]["payload"].update(
                source_packet_base64="!" * 12),
            lambda x: x["evidence_requests"][0]["payload"].update(revision=3),
            lambda x: x["evidence_requests"][0]["provenance"].update(
                input_sha256="0" * 64),
            lambda x: x["evidence_requests"][0]["payload"].update(profile="foreign"),
            lambda x: x["evidence_requests"][0]["provenance"].update(profile="foreign"),
            lambda x: x["evidence_requests"][0]["provenance"].update(
                simulator_instance="foreign-instance"),
            lambda x: x["evidence_requests"][0]["payload"].update(
                source_packet_base64="A" * 90000),
        ):
            value = copy.deepcopy(original)
            change(value)
            with self.assertRaises(ValueError):
                self.run_preflight(value)
        for invalid in (None, 42, [], "RUN-INVALID"):
            malformed = copy.deepcopy(original)
            malformed["sim_run_id"] = invalid
            with self.assertRaisesRegex(ValueError, "invalid simulator Run identity"):
                self.run_preflight(malformed)
        with self.assertRaises(ValueError):
            prepare_receiver_batch(original, "tenant-lab", original["sim_run_id"])
        with self.assertRaises(ValueError):
            prepare_receiver_batch(original, "../tenant", "RUN-2222222222222222")

    def test_idempotency_is_scoped_to_tenant_and_core_run(self):
        value = fixture()
        first = self.run_preflight(value)["observations"][0]["idempotency_key"]
        self.assertNotEqual(first, prepare_receiver_batch(
            value, "other-tenant", "RUN-2222222222222222")["observations"][0]["idempotency_key"])
        self.assertNotEqual(first, prepare_receiver_batch(
            value, "tenant-lab", "RUN-3333333333333333")["observations"][0]["idempotency_key"])


if __name__ == "__main__":
    unittest.main()
