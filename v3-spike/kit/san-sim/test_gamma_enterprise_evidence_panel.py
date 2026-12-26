"""Host-side ONTAP Evidence authorization boundary, focused offline tests."""
import unittest
from unittest.mock import patch, Mock
from types import SimpleNamespace
from gamma_observed_e17 import gamma_enterprise_evidence_panel, make_gamma_enterprise_reader
from portal.e17_authorized_dossier_read import DossierReadState

RUN = "RUN-ABCDEF0123456789"
PHASES = ("BASELINE", "DEGRADED", "RESTORED")


def receipts_for(tenant="tenant-a"):
    return [{"phase": phase, "core_run_id": RUN, "tenant_id": tenant,
             "external_id": f"ext-{index}", "evidence_id": f"EVD-{index}",
             "source_sha256": f"{index + 1:064x}"}
            for index, phase in enumerate(PHASES)]


class HostEvidenceTests(unittest.TestCase):
    def call(self, result, receipts=None):
        enterprise = Mock()
        enterprise.authorization = {"tenant_id": "tenant-a", "core_run_id": RUN, "authorized": True}
        enterprise.verify_three_phase_sources.return_value = {
            "phases": [{key: item[key] for key in ("phase", "external_id", "evidence_id", "source_sha256")}
                       for item in receipts_for()],
            "schema": "aiops.demo.enterprise-three-phase-readback.v1",
            "source_readback_verified": True,
            "source_to_core_provenance_verified": False,
            "source_evidence_attached_to_core": False,
            "tenant_acl_qualified": False, "core_admitted": False}
        if receipts is None:
            receipts = receipts_for()
        with patch("gamma_observed_e17.read_ontap_dossier", return_value=result) as reader:
            value = gamma_enterprise_evidence_panel(
                object(), RUN, scoped=object(), owners=object(),
                grant_store=object(), plays=object(), adapter=object(),
                receipts=receipts, enterprise_adapter=enterprise)
        return value, reader, enterprise


    def test_http_reader_factory_rechecks_e17_after_provider_lookup(self):
        dossier = {"synthetic_ui_fixture": True, "production_authorized": False,
                   "presentation": {"core_run_id": RUN, "tenant_id": "tenant-a",
                                    "source_packet_bytes_verified": True,
                                    "observations": [{"phase": p} for p in PHASES]}}
        enterprise = Mock()
        enterprise.authorization = {"tenant_id": "tenant-a", "core_run_id": RUN, "authorized": True}
        receipt_provider = Mock(return_value=receipts_for())
        adapter_provider = Mock(return_value=enterprise)
        callback = make_gamma_enterprise_reader(
            scoped=object(), owners=object(), grant_store=object(),
            plays=object(), adapter=object(), receipts_for_run=receipt_provider,
            enterprise_adapter_for_run=adapter_provider)
        with patch("gamma_observed_e17.read_ontap_dossier", side_effect=[
                SimpleNamespace(state=DossierReadState.ALLOWED, data=dossier),
                SimpleNamespace(state=DossierReadState.DENIED, data=None)]) as authorize:
            self.assertIsNone(callback(object(), RUN))
        self.assertEqual(authorize.call_count, 2)
        receipt_provider.assert_called_once_with(RUN)
        adapter_provider.assert_called_once_with(RUN)
        enterprise.verify_three_phase_sources.assert_not_called()

    def test_http_reader_factory_malformed_allowed_dossier_never_looks_up_secrets(self):
        receipts = Mock(side_effect=AssertionError("no receipt lookup"))
        enterprise = Mock(side_effect=AssertionError("no credential lookup"))
        callback = make_gamma_enterprise_reader(
            scoped=object(), owners=object(), grant_store=object(),
            plays=object(), adapter=object(), receipts_for_run=receipts,
            enterprise_adapter_for_run=enterprise)
        with patch("gamma_observed_e17.read_ontap_dossier",
                   return_value=SimpleNamespace(
                       state=DossierReadState.ALLOWED,
                       data={"synthetic_ui_fixture": True, "production_authorized": False,
                             "presentation": {"core_run_id": RUN, "tenant_id": "tenant-a",
                                              "source_packet_bytes_verified": True,
                                              "observations": [{"phase": "BASELINE"}]}})):
            self.assertIsNone(callback(object(), RUN))
        receipts.assert_not_called()
        enterprise.assert_not_called()

    def test_http_reader_factory_denied_session_never_looks_up_enterprise_credentials(self):
        receipts = Mock(side_effect=AssertionError("no receipt lookup"))
        enterprise = Mock(side_effect=AssertionError("no credential lookup"))
        callback = make_gamma_enterprise_reader(
            scoped=object(), owners=object(), grant_store=object(),
            plays=object(), adapter=object(), receipts_for_run=receipts,
            enterprise_adapter_for_run=enterprise)
        with patch("gamma_observed_e17.read_ontap_dossier",
                   return_value=SimpleNamespace(state=DossierReadState.DENIED, data=None)):
            self.assertIsNone(callback(object(), RUN))
        receipts.assert_not_called()
        enterprise.assert_not_called()

    def test_http_reader_factory_passes_only_run_to_trusted_providers(self):
        dossier = {"synthetic_ui_fixture": True, "production_authorized": False,
                   "presentation": {"core_run_id": RUN, "tenant_id": "tenant-a",
                                    "source_packet_bytes_verified": True,
                                    "observations": [{"phase": p} for p in PHASES]}}
        enterprise = Mock()
        enterprise.authorization = {"tenant_id": "tenant-a", "core_run_id": RUN, "authorized": True}
        enterprise.verify_three_phase_sources.return_value = {
            "schema": "aiops.demo.enterprise-three-phase-readback.v1",
            "source_readback_verified": True,
            "source_to_core_provenance_verified": False,
            "source_evidence_attached_to_core": False,
            "tenant_acl_qualified": False, "core_admitted": False,
            "phases": [{key: item[key] for key in
                        ("phase", "external_id", "evidence_id", "source_sha256")}
                       for item in receipts_for()]}
        receipt_provider = Mock(return_value=receipts_for())
        adapter_provider = Mock(return_value=enterprise)
        callback = make_gamma_enterprise_reader(
            scoped=object(), owners=object(), grant_store=object(),
            plays=object(), adapter=object(), receipts_for_run=receipt_provider,
            enterprise_adapter_for_run=adapter_provider)
        with patch("gamma_observed_e17.read_ontap_dossier",
                   return_value=SimpleNamespace(state=DossierReadState.ALLOWED, data=dossier)):
            value = callback(object(), RUN)
        self.assertTrue(value["source_readback_verified"])
        receipt_provider.assert_called_once_with(RUN)
        adapter_provider.assert_called_once_with(RUN)
        self.assertIsNone(callback(object(), "RUN-invalid"))
        self.assertEqual(receipt_provider.call_count, 1)
        self.assertEqual(adapter_provider.call_count, 1)

    def test_authorized_readback(self):
        dossier = {"synthetic_ui_fixture": True, "production_authorized": False,
                   "presentation": {"core_run_id": RUN, "tenant_id": "tenant-a",
                                    "source_packet_bytes_verified": True,
                                    "observations": [{"phase": p} for p in PHASES]}}
        result = SimpleNamespace(state=DossierReadState.ALLOWED, data=dossier)
        value, _, enterprise = self.call(result)
        self.assertTrue(value["source_readback_verified"])
        enterprise.verify_three_phase_sources.assert_called_once()

    def test_mismatched_evidence_identity_not_exposed(self):
        dossier = {"synthetic_ui_fixture": True, "production_authorized": False,
                   "presentation": {"core_run_id": RUN, "tenant_id": "tenant-a",
                                    "source_packet_bytes_verified": True,
                                    "observations": [{"phase": p} for p in PHASES]}}
        enterprise = Mock()
        enterprise.authorization = {"tenant_id": "tenant-a", "core_run_id": RUN, "authorized": True}
        enterprise.verify_three_phase_sources.return_value = {
            "schema": "aiops.demo.enterprise-three-phase-readback.v1",
            "source_readback_verified": True,
            "source_to_core_provenance_verified": False,
            "source_evidence_attached_to_core": False,
            "tenant_acl_qualified": False, "core_admitted": False,
            "phases": [{key: item[key] for key in
                        ("phase", "external_id", "evidence_id", "source_sha256")}
                       for item in receipts_for()]}
        enterprise.verify_three_phase_sources.return_value["phases"][2]["evidence_id"] = "EVD-FOREIGN"
        with patch("gamma_observed_e17.read_ontap_dossier",
                   return_value=SimpleNamespace(state=DossierReadState.ALLOWED, data=dossier)):
            value = gamma_enterprise_evidence_panel(
                object(), RUN, scoped=object(), owners=object(),
                grant_store=object(), plays=object(), adapter=object(),
                receipts=receipts_for(), enterprise_adapter=enterprise)
        self.assertIsNone(value)

    def test_unqualified_enterprise_result_not_exposed(self):
        dossier = {"synthetic_ui_fixture": True, "production_authorized": False,
                   "presentation": {"core_run_id": RUN, "tenant_id": "tenant-a",
                                    "source_packet_bytes_verified": True,
                                    "observations": [{"phase": p} for p in PHASES]}}
        with patch("gamma_observed_e17.read_ontap_dossier",
                   return_value=SimpleNamespace(state=DossierReadState.ALLOWED, data=dossier)):
            enterprise = Mock()
            enterprise.authorization = {"tenant_id": "tenant-a", "core_run_id": RUN, "authorized": True}
            enterprise.verify_three_phase_sources.return_value = {"source_readback_verified": True}
            result = gamma_enterprise_evidence_panel(
                object(), RUN, scoped=object(), owners=object(),
                grant_store=object(), plays=object(), adapter=object(),
                receipts=[{"phase": p, "core_run_id": RUN, "tenant_id": "tenant-a"} for p in PHASES],
                enterprise_adapter=enterprise)
            self.assertIsNone(result)

    def test_unapproved_adapter_never_reads_enterprise(self):
        dossier = {"synthetic_ui_fixture": True, "production_authorized": False,
                   "presentation": {"core_run_id": RUN, "tenant_id": "tenant-a",
                                    "source_packet_bytes_verified": True,
                                    "observations": [{"phase": p} for p in PHASES]}}
        enterprise = Mock()
        enterprise.authorization = {"tenant_id": "tenant-a", "core_run_id": RUN,
                                    "authorized": False}
        with patch("gamma_observed_e17.read_ontap_dossier",
                   return_value=SimpleNamespace(state=DossierReadState.ALLOWED, data=dossier)):
            value = gamma_enterprise_evidence_panel(
                object(), RUN, scoped=object(), owners=object(),
                grant_store=object(), plays=object(), adapter=object(),
                receipts=[{"phase": p, "core_run_id": RUN, "tenant_id": "tenant-a"}
                          for p in PHASES], enterprise_adapter=enterprise)
        self.assertIsNone(value)
        enterprise.verify_three_phase_sources.assert_not_called()

    def test_foreign_adapter_authorization_rejected_before_network(self):
        dossier = {"synthetic_ui_fixture": True, "production_authorized": False,
                   "presentation": {"core_run_id": RUN, "tenant_id": "tenant-a",
                                    "source_packet_bytes_verified": True,
                                    "observations": [{"phase": p} for p in PHASES]}}
        enterprise = Mock()
        enterprise.authorization = {"tenant_id": "tenant-b", "core_run_id": RUN, "authorized": True}
        with patch("gamma_observed_e17.read_ontap_dossier",
                   return_value=SimpleNamespace(state=DossierReadState.ALLOWED, data=dossier)):
            value = gamma_enterprise_evidence_panel(
                object(), RUN, scoped=object(), owners=object(),
                grant_store=object(), plays=object(), adapter=object(),
                receipts=[{"phase": p, "core_run_id": RUN, "tenant_id": "tenant-a"}
                          for p in PHASES], enterprise_adapter=enterprise)
        self.assertIsNone(value)
        enterprise.verify_three_phase_sources.assert_not_called()

    def test_denied_session_never_reads_enterprise(self):
        result = SimpleNamespace(state=None, data=None)
        value, _, enterprise = self.call(result)
        self.assertIsNone(value)
        enterprise.verify_three_phase_sources.assert_not_called()

    def test_foreign_receipt_never_reads_enterprise(self):
        dossier = {"synthetic_ui_fixture": True, "production_authorized": False,
                   "presentation": {"core_run_id": RUN, "tenant_id": "tenant-a",
                                    "source_packet_bytes_verified": True,
                                    "observations": [{"phase": p} for p in PHASES]}}
        receipts = [{"phase": p, "core_run_id": RUN,
                     "tenant_id": "tenant-b" if i == 2 else "tenant-a"}
                    for i, p in enumerate(PHASES)]
        value, _, enterprise = self.call(
            SimpleNamespace(state=DossierReadState.ALLOWED, data=dossier), receipts)
        self.assertIsNone(value)
        enterprise.verify_three_phase_sources.assert_not_called()


if __name__ == "__main__":
    unittest.main()
