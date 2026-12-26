"""Exercise the private optional LAB reader with actual source-byte checks."""
import base64
from dataclasses import dataclass, replace
import unittest
from unittest.mock import Mock

from observed_e17_dossier import make_ontap_reader, SCENARIO
from observed_enterprise_exchange import UnknownPublicationOutcome
from storage_play_publication import prepare_observed_evidence_handoff
import test_storage_play_binding as fixtures


@dataclass(frozen=True)
class Scope:
    issuer: str = "lab"
    audience: str = "portal"
    subject: str = "operator"
    tenant: str = "tenant-lab"
    run_id: str = "RUN-2222222222222222"
    incident_id: str = "INC-LAB"
    context_sha256: str = "a" * 64


class ReaderTests(unittest.TestCase):
    def setUp(self):
        fixture = fixtures.BindingTests()
        fixture.setUp()
        receipt = fixture.receipt
        handoff = prepare_observed_evidence_handoff(receipt, SCENARIO)
        self.scope = Scope()
        self.ids = [f"EVD-{i:016X}" for i in range(1, 4)]
        self.row = dict(evidence_ids=self.ids.copy(), scope=self.scope, receipt=receipt,
                        classification=handoff["classification"],
                        play_receipt_sha256=handoff["play_receipt_sha256"])
        self.adapter = Mock(spec=["authorize", "read_source"])
        self.adapter.authorize.return_value = dict(tenant_id=self.scope.tenant,
            core_run_id=self.scope.run_id, authorized=True)
        self.packets = {d["external_id"]: d["payload"] for d in handoff["evidence_requests"]}

        def read(tenant, run, external_id):
            payload = self.packets[external_id]
            return dict(evidence_id=self.ids[payload["revision"]-1], tenant_id=tenant, core_run_id=run, external_id=external_id,
                        source_sha256=payload["input_sha256"],
                        source_bytes=base64.b64decode(payload["source_packet_base64"]))

        self.adapter.read_source.side_effect = read
        self.reader = make_ontap_reader(load_bound_play=lambda scope: self.row,
                                        adapter=self.adapter)

    def test_scoped_three_phase_projection(self):
        data = self.reader(self.scope)
        self.assertEqual(data["scope"], self.scope)
        dossier = data["dossier"]
        self.assertIs(dossier["synthetic_ui_fixture"], True)
        self.assertEqual(dossier["incident_id"], self.scope.incident_id)
        projection = dossier["presentation"]
        self.assertEqual([o["phase"] for o in projection["observations"]],
                         ["BASELINE", "DEGRADED", "RESTORED"])
        self.assertEqual(self.adapter.read_source.call_count, 3)
        self.assertEqual([x["evidence_id"] for x in projection["observations"]], self.ids)
        self.assertEqual([x["revision"] for x in projection["observations"]], [1, 2, 3])
        self.assertEqual([x["active_paths"] for x in dossier["symptoms"]["observations"]], [2, 1, 2])
        self.assertNotIn("source_bytes", str(dossier))
        for key in ("canonical_incident_admitted", "diagnostic_ai_qualified",
                    "action_executed", "gamma_readback_qualified", "production_authorized"):
            self.assertIs(projection[key], False)

    def test_foreign_scope_before_io(self):
        for key in vars(self.scope):
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.reader(replace(self.scope, **{key: "foreign"}))
        self.adapter.authorize.assert_not_called()
        self.adapter.read_source.assert_not_called()

    def test_missing_lab_classification_or_changed_play(self):
        for key in ("classification", "play_receipt_sha256"):
            saved = self.row.pop(key)
            with self.assertRaises(ValueError):
                self.reader(self.scope)
            self.row[key] = saved
        self.adapter.authorize.assert_not_called()

    def test_missing_duplicate_or_malformed_ids_rejected_before_io(self):
        for ids in (None, self.ids[:2], [self.ids[0]] * 3, [*self.ids[:2], "bad"]):
            self.row["evidence_ids"] = ids
            with self.assertRaises(ValueError):
                self.reader(self.scope)
        self.adapter.authorize.assert_not_called()
        self.adapter.read_source.assert_not_called()

    def test_same_bytes_different_server_id_stops_at_first_mismatch(self):
        self.row["evidence_ids"][1] = "EVD-FFFFFFFFFFFFFFFF"
        with self.assertRaises(UnknownPublicationOutcome):
            self.reader(self.scope)
        self.assertEqual(self.adapter.read_source.call_count, 2)

    def test_denied_source_read(self):
        self.adapter.authorize.return_value["authorized"] = False
        with self.assertRaises(UnknownPublicationOutcome):
            self.reader(self.scope)
        self.adapter.read_source.assert_not_called()

    def test_invalid_source_bytes(self):
        next(iter(self.packets.values()))["source_packet_base64"] = "AAAA"
        with self.assertRaises(UnknownPublicationOutcome):
            self.reader(self.scope)
