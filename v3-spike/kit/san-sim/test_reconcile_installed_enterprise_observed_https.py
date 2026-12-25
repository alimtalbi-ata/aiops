"""The restart reconciliation entrypoint never exposes a submit method."""
import os
import unittest
from unittest.mock import patch

from reconcile_installed_enterprise_observed_https import main


class RestartReconciliationTests(unittest.TestCase):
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
