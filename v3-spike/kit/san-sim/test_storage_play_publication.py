import copy
import hashlib
import json
import unittest
from unittest.mock import patch, Mock

import test_storage_play_binding as binding_fixtures
from storage_play_publication import (publish_bound_model, observed_evidence_manifest,
                                      prepare_observed_evidence_handoff,
                                      verify_observed_evidence_readback,
                                      check_legacy_evidence_transport_bounds,
                                      prepare_compact_observed_evidence,
                                      verify_observed_readback_against_play,
                                      submit_observed_evidence_once)


class PublicationLinkTests(unittest.TestCase):
    def test_readback_must_match_revalidated_original_play_not_forged_handoff(self):
        fixture = binding_fixtures.BindingTests()
        fixture.setUp()
        receipt = fixture.receipt
        scenario = receipt["scenario_id"]
        expected = prepare_observed_evidence_handoff(receipt, scenario)["evidence_requests"]
        verified = verify_observed_readback_against_play(receipt, scenario, copy.deepcopy(expected))
        self.assertTrue(verified["source_play_revalidated"])
        self.assertFalse(verified["authenticated_server_readback_qualified"])
        forged = copy.deepcopy(expected)
        forged[1]["payload"]["signals"]["active_paths"] = 2
        with self.assertRaisesRegex(ValueError, "content mismatch"):
            verify_observed_readback_against_play(receipt, scenario, forged)
        modified_source = copy.deepcopy(receipt)
        modified_source["phases"][1]["draft"]["evidence_request"]["payload"]["signals"]["active_paths"] = 2
        with self.assertRaises(ValueError):
            verify_observed_readback_against_play(modified_source, scenario, expected)

    def test_real_ontap_receipt_integrates_binding_manifest_handoff_and_readback(self):
        fixture = binding_fixtures.BindingTests()
        fixture.setUp()
        receipt = fixture.receipt
        scenario = receipt["scenario_id"]
        handoff = prepare_observed_evidence_handoff(receipt, scenario)
        manifest = observed_evidence_manifest(receipt, scenario)
        self.assertEqual(handoff["observations_sha256"], manifest["observations_sha256"])
        self.assertEqual(handoff["play_receipt_sha256"], manifest["play_receipt_sha256"])
        self.assertEqual(len(handoff["evidence_requests"]), 3)
        check_legacy_evidence_transport_bounds(handoff)
        result = verify_observed_evidence_readback(
            handoff, list(reversed(copy.deepcopy(handoff["evidence_requests"]))))
        self.assertEqual(result["matched_count"], 3)
        compact = prepare_compact_observed_evidence(receipt, scenario)
        self.assertEqual(compact["observations_sha256"], manifest["observations_sha256"])
        self.assertFalse(compact["enterprise_publication_performed"])
        forged = copy.deepcopy(receipt)
        forged["phases"][1]["draft"]["evidence_request"]["payload"]["signals"]["active_paths"] = 2
        with self.assertRaises(ValueError):
            prepare_observed_evidence_handoff(forged, scenario)
        with self.assertRaises(ValueError):
            prepare_compact_observed_evidence(forged, scenario)

    def test_compact_preview_keeps_source_packet_only_in_original_handoff(self):
        requests = [{"source": "aiops-storage-sim-lab/v1",
                     "external_id": f"obs-{i}",
                     "provenance": {"synthetic": True, "scope": "LAB"},
                     "payload": {"source_packet_base64": "QUJD",
                                 "input_sha256": str(i) * 64}}
                    for i in (1, 2, 3)]
        receipt = {"phases": [{"draft": {"evidence_request": req}}
                              for req in requests]}
        manifest = {"sim_run_id": "RUN-1234567890ABCDEF",
                    "play_receipt_sha256": "a" * 64,
                    "observations_sha256": "b" * 64,
                    "observations": [
                        {"external_id": req["external_id"], "source": req["source"],
                         "input_sha256": req["payload"]["input_sha256"]}
                        for req in requests]}
        with patch("storage_play_publication.observed_evidence_manifest",
                   return_value=manifest):
            preview = prepare_compact_observed_evidence(receipt,
                                                        "storage.block.ontap.path-loss")
        self.assertEqual(len(preview["records"]), 3)
        self.assertNotIn("source_packet_base64", preview["records"][0]["payload"])
        self.assertEqual(preview["records"][0]["source_packet_reference"]["input_sha256"], "1" * 64)
        self.assertFalse(preview["source_packet_transport_qualified"])
        self.assertFalse(preview["enterprise_publication_performed"])
        self.assertEqual(requests[0]["payload"]["source_packet_base64"], "QUJD")

    def test_legacy_evidence_size_gate_never_truncates_source_packet(self):
        requests = [{"external_id": f"obs-{i}", "payload": {
            "source_packet_base64": "A" * 87384}} for i in range(3)]
        handoff = {
            "schema": "aiops.demo.storage-observed-evidence-handoff.v1",
            "classification": "SYNTHETIC_LAB_OBSERVED_DRAFTS",
            "enterprise_publication_performed": False,
            "production_authorized": False,
            "evidence_requests": requests,
        }
        with self.assertRaisesRegex(ValueError, "exceeds"):
            check_legacy_evidence_transport_bounds(handoff)
        self.assertEqual(len(requests[0]["payload"]["source_packet_base64"]), 87384)
        small = {**handoff, "evidence_requests": [
            {"external_id": f"obs-{i}", "payload": {
                "source_packet_base64": "QUJD"}} for i in range(3)]}
        result = check_legacy_evidence_transport_bounds(small)
        self.assertTrue(result["size_preflight_passed"])
        self.assertFalse(result["endpoint_contract_qualified"])

    def test_observed_readback_rejects_missing_duplicate_and_forged_payload(self):
        requests = [
            {"external_id": f"obs-{i}", "source": "aiops-storage-sim-lab/v1",
             "payload": {"input_sha256": str(i) * 64},
             "provenance": {"synthetic": True, "scope": "LAB"}}
            for i in (1, 2, 3)]
        handoff = {
            "schema": "aiops.demo.storage-observed-evidence-handoff.v1",
            "classification": "SYNTHETIC_LAB_OBSERVED_DRAFTS",
            "production_authorized": False,
            "enterprise_publication_performed": False,
            "observed_drafts_persisted": False,
            "evidence_requests": requests,
            "scenario_id": "storage.block.ontap.path-loss",
            "sim_run_id": "RUN-1234567890ABCDEF",
            "observations_sha256": "a" * 64,
        }
        result = verify_observed_evidence_readback(handoff, list(reversed(requests)))
        self.assertEqual(result["matched_count"], 3)
        self.assertFalse(result["authenticated_server_readback_qualified"])
        import copy
        for rows in (requests[:2], [requests[0]] * 3,
                     [{**requests[0], "payload": {"input_sha256": "forged"}},
                      requests[1], requests[2]]):
            with self.assertRaises(ValueError):
                verify_observed_evidence_readback(handoff, copy.deepcopy(rows))

    def test_handoff_copies_exact_drafts_without_publishing(self):
        scenario = "storage.block.ontap.path-loss"
        requests = [
            {"external_id": f"obs-{i}", "source": "aiops-storage-sim-lab/v1",
             "payload": {"input_sha256": str(i) * 64, "source_packet_base64": "QUJD"},
             "provenance": {"synthetic": True, "scope": "LAB"}}
            for i in (1, 2, 3)]
        receipt = {"phases": [{"draft": {"evidence_request": request}}
                              for request in requests]}
        identities = [{"external_id": req["external_id"], "source": req["source"],
                       "input_sha256": req["payload"]["input_sha256"]}
                      for req in requests]
        manifest = {"sim_run_id": "RUN-1234567890ABCDEF",
                    "play_receipt_sha256": "a" * 64,
                    "observations_sha256": "b" * 64, "observations": identities}
        with patch("storage_play_publication.observed_evidence_manifest",
                   return_value=manifest), \
             patch("storage_ingestion_adapter.publish_lab") as send:
            handoff = prepare_observed_evidence_handoff(receipt, scenario)
            send.assert_not_called()
        self.assertEqual(handoff["evidence_requests"], requests)
        self.assertFalse(handoff["enterprise_publication_performed"])
        self.assertFalse(handoff["transport_contract_qualified"])
        requests[0]["payload"]["input_sha256"] = "tampered"
        self.assertEqual(handoff["evidence_requests"][0]["payload"]["input_sha256"], "1" * 64)

    def test_observed_manifest_is_read_only_and_preserves_phase_digests(self):
        scenario = "storage.block.ontap.path-loss"
        receipt = {"phases": [
            {"phase": phase, "revision": i,
             "draft": {"evidence_request": {
                 "source": "aiops-storage-sim-lab/v1",
                 "external_id": f"RUN-1234567890ABCDEF:instance:{i}",
                 "payload": {"input_sha256": str(i) * 64},
                 "provenance": {"source_contract": "aiops-storage-mock/v1",
                                "scope": "LAB"}}}}
            for i, phase in enumerate(("BASELINE", "DEGRADED", "RESTORED"), 1)]}
        binding = {"sim_run_id": "RUN-1234567890ABCDEF",
                   "play_receipt_sha256": "a" * 64}
        with patch("storage_play_publication.bind_play_receipt", return_value=binding), \
             patch("storage_ingestion_adapter.publish_lab") as send:
            manifest = observed_evidence_manifest(receipt, scenario)
            send.assert_not_called()
        self.assertEqual(len(manifest["observations"]), 3)
        canonical = json.dumps(manifest["observations"], sort_keys=True,
                               separators=(",", ":"), ensure_ascii=False).encode()
        self.assertEqual(manifest["observations_sha256"], hashlib.sha256(canonical).hexdigest())
        self.assertEqual([x["input_sha256"] for x in manifest["observations"]],
                         [str(i) * 64 for i in (1, 2, 3)])
        self.assertFalse(manifest["observed_drafts_persisted"])
        self.assertFalse(manifest["enterprise_publication_performed"])

    def test_explicit_one_attempt_keeps_observed_and_model_evidence_distinct(self):
        binding = {"sim_run_id": "RUN-1234567890ABCDEF",
                   "play_receipt_sha256": "a" * 64}
        publication = {"schema": "aiops.demo.storage-publication-receipt.v1",
                       "scenario_id": "storage.block.ontap.path-loss", "tick": 1,
                       "classification": "SYNTHETIC_LAB_PUBLICATION",
                       "production_authorized": False,
                       "run_id": "RUN-ABCDEF0123456789",
                       "incident_id": "INC-CI-INGEST-" + "b" * 32,
                       "evidence_count": 4,
                       "core_evidence_readback_reported": True,
                       "gamma_readback_qualified": False,
                       "verify_qualified": False}
        publisher = Mock()
        with patch("storage_play_publication.observed_evidence_manifest", return_value=binding), \
             patch("storage_ingestion_adapter.publish_lab", return_value=publication) as send:
            result = publish_bound_model({}, "storage.block.ontap.path-loss",
                                         1, 18110, 18112, "x" * 40,
                                         publisher=publisher)
        send.assert_called_once()
        self.assertEqual(result["sim_run_id"], binding["sim_run_id"])
        self.assertNotEqual(result["sim_run_id"], result["core_run_id"])
        self.assertEqual(result["observed_evidence_manifest"], binding)
        self.assertFalse(result["observed_drafts_persisted"])
        self.assertFalse(result["gamma_readback_qualified"])
        self.assertFalse(result["production_authorized"])

    def test_rejects_forged_core_publication_receipt(self):
        scenario = "storage.block.ontap.path-loss"
        manifest = {"sim_run_id": "RUN-1234567890ABCDEF",
                    "play_receipt_sha256": "a" * 64}
        base = {"schema": "aiops.demo.storage-publication-receipt.v1",
                "scenario_id": scenario, "tick": 1,
                "classification": "SYNTHETIC_LAB_PUBLICATION",
                "production_authorized": False,
                "gamma_readback_qualified": False, "verify_qualified": False,
                "core_evidence_readback_reported": True,
                "evidence_count": 4,
                "run_id": "RUN-ABCDEF0123456789",
                "incident_id": "INC-CI-INGEST-" + "b" * 32}
        for field, value in (("schema", "foreign"), ("tick", True),
                             ("evidence_count", True),
                             ("core_evidence_readback_reported", False),
                             ("gamma_readback_qualified", True),
                             ("production_authorized", True),
                             ("run_id", "foreign"),
                             ("run_id", manifest["sim_run_id"]),
                             ("incident_id", "foreign")):
            with self.subTest(field=field):
                forged = {**base, field: value}
                with patch("storage_play_publication.observed_evidence_manifest",
                           return_value=manifest), \
                     patch("storage_ingestion_adapter.publish_lab",
                           return_value=forged) as send:
                    with self.assertRaisesRegex(ValueError, "classification"):
                        publish_bound_model({}, scenario, 1, 18110, 18112,
                                            "x" * 40, publisher=Mock())
                    send.assert_called_once()

    def test_uncertain_publication_failure_is_not_retried(self):
        binding = {"sim_run_id": "RUN-1234567890ABCDEF",
                   "play_receipt_sha256": "a" * 64}
        sender = Mock()
        with patch("storage_play_publication.observed_evidence_manifest", return_value=binding), \
             patch("storage_ingestion_adapter.publish_lab",
                   side_effect=TimeoutError("ambiguous write")) as send:
            with self.assertRaises(TimeoutError):
                publish_bound_model({}, "storage.block.ontap.path-loss",
                                    1, 18110, 18112, "x" * 40, publisher=sender)
            send.assert_called_once()

    def test_invalid_play_or_missing_publisher_cannot_publish(self):
        sender = Mock()
        with patch("storage_play_publication.observed_evidence_manifest", side_effect=ValueError("invalid")), \
             patch("storage_ingestion_adapter.publish_lab") as send:
            with self.assertRaises(ValueError):
                publish_bound_model({}, "storage.block.ontap.path-loss",
                                    1, 18110, 18112, "x" * 40, publisher=sender)
            send.assert_not_called()
        with patch("storage_play_publication.observed_evidence_manifest", return_value={"sim_run_id": "RUN-1234567890ABCDEF", "play_receipt_sha256": "a"*64}), \
             patch("storage_ingestion_adapter.publish_lab") as send:
            with self.assertRaisesRegex(ValueError, "trusted publisher"):
                publish_bound_model({}, "storage.block.ontap.path-loss",
                                    1, 18110, 18112, "x" * 40, publisher=None)
            send.assert_not_called()


    def test_explicit_observed_handoff_reads_back_original_three_packets(self):
        fixture = binding_fixtures.BindingTests()
        fixture.setUp()
        receipt = fixture.receipt
        scenario = receipt["scenario_id"]
        drafts = prepare_observed_evidence_handoff(receipt, scenario)["evidence_requests"]
        sent = []
        def submit(request):
            sent.append(request)
            return {"external_id": request["external_id"], "evidence_id": f"EVD-{len(sent):016X}"}
        def readback(ids):
            self.assertEqual(ids, tuple(f"EVD-{i:016X}" for i in range(1, 4)))
            return [{**copy.deepcopy(draft), "evidence_id": eid}
                    for draft, eid in zip(reversed(drafts), reversed(ids))]
        result = submit_observed_evidence_once(receipt, scenario, submit=submit, readback=readback)
        self.assertEqual(len(sent), 3)
        self.assertEqual(result["content_check"]["matched_count"], 3)
        self.assertFalse(result["authenticated_server_readback_qualified"])
        self.assertFalse(result["tenant_acl_qualified"])
        self.assertFalse(result["gamma_readback_qualified"])

    def test_explicit_handoff_rejects_foreign_ids_and_does_not_retry_timeout(self):
        fixture = binding_fixtures.BindingTests()
        fixture.setUp()
        receipt = fixture.receipt
        scenario = receipt["scenario_id"]
        drafts = prepare_observed_evidence_handoff(receipt, scenario)["evidence_requests"]
        counter = []
        def submit(request):
            counter.append(request)
            if len(counter) == 2:
                raise TimeoutError("ambiguous second write")
            return {"external_id": request["external_id"], "evidence_id": "EVD-0000000000000001"}
        reader = Mock()
        with self.assertRaises(TimeoutError):
            submit_observed_evidence_once(receipt, scenario, submit=submit, readback=reader)
        self.assertEqual(len(counter), 2)
        reader.assert_not_called()
        def valid_submit(request):
            return {"external_id": request["external_id"],
                    "evidence_id": f"EVD-{int(request['payload']['revision']):016X}"}
        def foreign_readback(ids):
            return [{**copy.deepcopy(draft), "evidence_id": "EVD-FFFFFFFFFFFFFFFF"}
                    for draft in drafts]
        with self.assertRaisesRegex(ValueError, "readback IDs mismatch"):
            submit_observed_evidence_once(receipt, scenario, submit=valid_submit,
                                          readback=foreign_readback)
        def crosswired_readback(ids):
            # Valid IDs and original content, but IDs assigned to wrong packets.
            return [{**copy.deepcopy(draft), "evidence_id": ids[(i + 1) % 3]}
                    for i, draft in enumerate(drafts)]
        with self.assertRaisesRegex(ValueError, "readback identity mismatch"):
            submit_observed_evidence_once(receipt, scenario, submit=valid_submit,
                                          readback=crosswired_readback)
        for malformed in (None, [], {"unexpected": "object"}):
            with self.subTest(malformed=malformed):
                def malformed_readback(ids):
                    return [{**copy.deepcopy(drafts[0]), "evidence_id": malformed},
                            {**copy.deepcopy(drafts[1]), "evidence_id": ids[1]},
                            {**copy.deepcopy(drafts[2]), "evidence_id": ids[2]}]
                with self.assertRaisesRegex(ValueError, "readback IDs mismatch"):
                    submit_observed_evidence_once(receipt, scenario, submit=valid_submit,
                                                  readback=malformed_readback)


    def test_explicit_handoff_rejects_source_play_changed_during_callbacks(self):
        fixture = binding_fixtures.BindingTests()
        fixture.setUp()
        receipt = fixture.receipt
        scenario = receipt["scenario_id"]
        drafts = prepare_observed_evidence_handoff(receipt, scenario)["evidence_requests"]
        calls = []
        def submit(request):
            calls.append(request)
            return {"external_id": request["external_id"],
                    "evidence_id": f"EVD-{len(calls):016X}"}
        def readback(ids):
            return [{**copy.deepcopy(draft), "evidence_id": eid}
                    for draft, eid in zip(drafts, ids)]
        with patch("storage_play_publication.verify_observed_readback_against_play",
                   return_value={"play_receipt_sha256": "0" * 64}) as verify:
            with self.assertRaisesRegex(ValueError, "source play changed"):
                submit_observed_evidence_once(receipt, scenario, submit=submit,
                                              readback=readback)
        self.assertEqual(len(calls), 3)
        verify.assert_called_once()



    def test_explicit_handoff_rejects_real_source_mutation_during_submit(self):
        fixture = binding_fixtures.BindingTests()
        fixture.setUp()
        receipt = fixture.receipt
        scenario = receipt["scenario_id"]
        drafts = prepare_observed_evidence_handoff(receipt, scenario)["evidence_requests"]
        sent = []
        def submit(request):
            sent.append(request)
            if len(sent) == 3:
                # The caller still owns this mutable object. The independently
                # revalidated source must not silently change after preflight.
                receipt["phases"][0]["draft"]["evidence_request"]["source"] = "foreign-source"
            return {"external_id": request["external_id"],
                    "evidence_id": f"EVD-{len(sent):016X}"}
        def readback(ids):
            return [{**copy.deepcopy(draft), "evidence_id": eid}
                    for draft, eid in zip(drafts, ids)]
        with self.assertRaises(ValueError):
            submit_observed_evidence_once(receipt, scenario, submit=submit,
                                          readback=readback)
        self.assertEqual(len(sent), 3)



    def test_legacy_bounds_use_actual_json_wire_encoding(self):
        fixture = binding_fixtures.BindingTests()
        fixture.setUp()
        receipt = fixture.receipt
        handoff = prepare_observed_evidence_handoff(receipt, receipt["scenario_id"])
        draft = handoff["evidence_requests"][0]
        # The compact representation fits, while the actual legacy HTTP
        # transport's default JSON separators exceed the 64 KiB cap.
        key = "wire_size_regression_padding"
        draft[key] = ""
        compact = lambda: len(json.dumps(draft, allow_nan=False,
                                          separators=(",", ":")).encode("utf-8"))
        draft[key] = "x" * (65536 - compact())
        self.assertEqual(compact(), 65536)
        self.assertGreater(len(json.dumps(draft, allow_nan=False).encode("utf-8")), 65536)
        with self.assertRaisesRegex(ValueError, "exceeds existing Evidence transport bounds"):
            check_legacy_evidence_transport_bounds(handoff)



    def test_oversized_legacy_wire_packet_prevents_all_submit_callbacks(self):
        fixture = binding_fixtures.BindingTests()
        fixture.setUp()
        receipt = fixture.receipt
        scenario = receipt["scenario_id"]
        handoff = prepare_observed_evidence_handoff(receipt, scenario)
        draft = handoff["evidence_requests"][0]
        draft["wire_size_regression_padding"] = "x" * 65536
        submit = Mock(side_effect=AssertionError("must not submit"))
        readback = Mock(side_effect=AssertionError("must not read back"))
        with patch("storage_play_publication.prepare_observed_evidence_handoff",
                   return_value=handoff):
            with self.assertRaisesRegex(ValueError, "exceeds existing Evidence transport bounds"):
                submit_observed_evidence_once(receipt, scenario,
                                              submit=submit, readback=readback)
        submit.assert_not_called()
        readback.assert_not_called()



    def test_duplicate_observed_external_id_preflight_performs_zero_writes(self):
        fixture = binding_fixtures.BindingTests()
        fixture.setUp()
        receipt = fixture.receipt
        scenario = receipt["scenario_id"]
        handoff = prepare_observed_evidence_handoff(receipt, scenario)
        handoff["evidence_requests"][1]["external_id"] = (
            handoff["evidence_requests"][0]["external_id"])
        submit = Mock(side_effect=AssertionError("must not submit"))
        readback = Mock(side_effect=AssertionError("must not read back"))
        with patch("storage_play_publication.prepare_observed_evidence_handoff",
                   return_value=handoff):
            with self.assertRaisesRegex(ValueError, "duplicate or invalid observed Evidence"):
                submit_observed_evidence_once(receipt, scenario,
                                              submit=submit, readback=readback)
        submit.assert_not_called()
        readback.assert_not_called()



    def test_readback_rejects_modified_claim_and_confidence(self):
        fixture = binding_fixtures.BindingTests()
        fixture.setUp()
        receipt = fixture.receipt
        scenario = receipt["scenario_id"]
        handoff = prepare_observed_evidence_handoff(receipt, scenario)
        originals = handoff["evidence_requests"]
        for field, value in (("claim", "forged diagnostic claim"),
                             ("confidence", 0.123456)):
            with self.subTest(field=field):
                forged = copy.deepcopy(originals)
                forged[0][field] = value
                with self.assertRaisesRegex(ValueError, "content mismatch"):
                    verify_observed_evidence_readback(handoff, forged)



    def test_readback_rejects_boolean_confidence_for_numeric_one(self):
        fixture = binding_fixtures.BindingTests()
        fixture.setUp()
        receipt = fixture.receipt
        handoff = prepare_observed_evidence_handoff(receipt, receipt["scenario_id"])
        originals = handoff["evidence_requests"]
        forged = copy.deepcopy(originals)
        # Python considers True == 1 and False == 0. Evidence JSON types
        # must not silently change even when their Python values compare equal.
        forged[0]["confidence"] = True
        originals[0]["confidence"] = 1
        self.assertEqual(forged[0]["confidence"], originals[0]["confidence"])
        with self.assertRaisesRegex(ValueError, "content mismatch"):
            verify_observed_evidence_readback(handoff, forged)



    def test_readback_rejects_nested_json_type_substitution(self):
        fixture = binding_fixtures.BindingTests()
        fixture.setUp()
        receipt = fixture.receipt
        handoff = prepare_observed_evidence_handoff(receipt, receipt["scenario_id"])
        for section in ("provenance", "payload"):
            with self.subTest(section=section):
                forged = copy.deepcopy(handoff["evidence_requests"])
                # Equality of nested dicts otherwise treats 1 and True alike.
                handoff["evidence_requests"][0][section]["type_probe"] = 1
                forged[0][section]["type_probe"] = True
                self.assertEqual(forged[0][section], handoff["evidence_requests"][0][section])
                with self.assertRaisesRegex(ValueError, "content mismatch"):
                    verify_observed_evidence_readback(handoff, forged)
                del handoff["evidence_requests"][0][section]["type_probe"]



if __name__ == "__main__":
    unittest.main()
