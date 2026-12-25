"""The restart reconciliation entrypoint never exposes a submit method."""
import io
import json
import os
import unittest
from unittest.mock import patch, MagicMock

from reconcile_installed_enterprise_observed_https import main


class RestartReconciliationTests(unittest.TestCase):
    def test_success_uses_get_only_facade_without_submit(self):
        env = {
            "AIOPS_DEMO_OBSERVED_ENTERPRISE_HTTPS_ORIGIN": "https://enterprise.example.test",
            "AIOPS_DEMO_OBSERVED_ENTERPRISE_SERVICE_TOKEN": "short-lived-test-token",
            "AIOPS_DEMO_OBSERVED_AUTHORIZED_TENANT": "tenant-lab",
            "AIOPS_DEMO_OBSERVED_AUTHORIZED_CORE_RUN": "RUN-2222222222222222",
        }
        from test_storage_play_binding import BindingTests
        source = BindingTests()
        source.setUp()
        receipt = source.receipt
        adapter = MagicMock()
        adapter.authorize.return_value = {
            "tenant_id": env["AIOPS_DEMO_OBSERVED_AUTHORIZED_TENANT"],
            "core_run_id": env["AIOPS_DEMO_OBSERVED_AUTHORIZED_CORE_RUN"],
            "authorized": True}
        adapter.read_source.return_value = {"source_bytes": b"original"}
        result = {
            "schema": "aiops.demo.enterprise-source-only-readback.v1",
            "tenant_id": "tenant-lab",
            "core_run_id": "RUN-2222222222222222",
            "matched_count": 3, "write_attempts": 0,
            "source_packet_bytes_verified": True,
            "full_provenance_envelope_verified": False,
            "authenticated_server_readback_qualified": False,
            "gamma_readback_qualified": False,
            "production_authorized": False}
        with patch.dict(os.environ, env) , \
                patch("reconcile_installed_enterprise_observed_https.BindingTests") as fixture , \
                patch("reconcile_installed_enterprise_observed_https.EnterpriseObservedHTTPAdapter",
                      return_value=adapter) , \
                patch("reconcile_installed_enterprise_observed_https.reconcile_observed_sources_read_only",
                      return_value=result) as reconcile:
            fixture.return_value.receipt = receipt
            with patch("sys.stdout", new_callable=io.StringIO) as stdout:
                main()
            output = json.loads(stdout.getvalue())
            self.assertIs(output["synthetic_ui_fixture"], True)
            self.assertFalse(output["presentation"]["canonical_incident_admitted"])
            self.assertNotIn("short-lived-test-token", stdout.getvalue())
        args, kwargs = reconcile.call_args
        facade = kwargs["adapter"]
        self.assertFalse(hasattr(facade, "submit"))
        self.assertEqual(args[:4], (receipt, receipt["scenario_id"], "tenant-lab",
                                    "RUN-2222222222222222"))
        self.assertEqual(facade.authorize("tenant-lab", "RUN-2222222222222222"),
                         adapter.authorize.return_value)
        self.assertEqual(facade.read_source("tenant-lab", "RUN-2222222222222222", "id"),
                         adapter.read_source.return_value)
        adapter.submit.assert_not_called()

    def test_incomplete_readback_abstains_and_never_submits(self):
        env = {
            "AIOPS_DEMO_OBSERVED_ENTERPRISE_HTTPS_ORIGIN": "https://enterprise.example.test",
            "AIOPS_DEMO_OBSERVED_ENTERPRISE_SERVICE_TOKEN": "short-lived-test-token",
            "AIOPS_DEMO_OBSERVED_AUTHORIZED_TENANT": "tenant-lab",
            "AIOPS_DEMO_OBSERVED_AUTHORIZED_CORE_RUN": "RUN-2222222222222222",
        }
        adapter = MagicMock()
        with (
                patch.dict(os.environ, env),
                patch("reconcile_installed_enterprise_observed_https.BindingTests") as fixture,
                patch("reconcile_installed_enterprise_observed_https.EnterpriseObservedHTTPAdapter",
                      return_value=adapter),
                patch("reconcile_installed_enterprise_observed_https.reconcile_observed_sources_read_only",
                      return_value={
                          "matched_count": 2, "write_attempts": 0,
                          "source_packet_bytes_verified": False,
                          "full_provenance_envelope_verified": False,
                          "authenticated_server_readback_qualified": False,
                          "gamma_readback_qualified": False,
                          "production_authorized": False
                      }) as reconcile):
            fixture.return_value.receipt = {"scenario_id": "ONTAP"}
            with self.assertRaisesRegex(ValueError, "invariant failed"):
                main()
            self.assertFalse(hasattr(reconcile.call_args.kwargs["adapter"], "submit"))
            adapter.submit.assert_not_called()

    def test_requires_enterprise_token_before_network(self):
        with patch.dict(os.environ, {
            "AIOPS_DEMO_OBSERVED_ENTERPRISE_HTTPS_ORIGIN": "https://enterprise.example.test",
            "AIOPS_DEMO_OBSERVED_ENTERPRISE_SERVICE_TOKEN": "",
            "AIOPS_DEMO_OBSERVED_AUTHORIZED_TENANT": "tenant-lab",
            "AIOPS_DEMO_OBSERVED_AUTHORIZED_CORE_RUN": "RUN-2222222222222222",
        }):
            with patch("reconcile_installed_enterprise_observed_https.reconcile_observed_sources_read_only") as reconcile:
                with self.assertRaisesRegex(ValueError, "SERVICE_TOKEN"):
                    main()
                reconcile.assert_not_called()


if __name__ == "__main__":
    unittest.main()
