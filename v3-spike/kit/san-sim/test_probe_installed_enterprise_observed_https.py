"""The installed Enterprise probe is strictly opt-in, even in CI."""
import os
import unittest
from unittest.mock import patch

from probe_installed_enterprise_observed_https import main


class InstalledProbeAdmissionTests(unittest.TestCase):
    def test_refuses_write_without_explicit_acknowledgement(self):
        with patch.dict(os.environ, {
            "AIOPS_DEMO_OBSERVED_PROBE_EXPLICIT_WRITE": "NO",
            "AIOPS_DEMO_OBSERVED_ENTERPRISE_HTTPS_ORIGIN": "https://enterprise.example.test",
            "AIOPS_DEMO_OBSERVED_ENTERPRISE_SERVICE_TOKEN": "fixture",
            "AIOPS_DEMO_OBSERVED_AUTHORIZED_TENANT": "tenant-lab",
            "AIOPS_DEMO_OBSERVED_AUTHORIZED_CORE_RUN": "RUN-2222222222222222",
        }):
            with patch("probe_installed_enterprise_observed_https.publish_observed_sources_once") as write:
                with self.assertRaisesRegex(ValueError, "explicit write acknowledgement"):
                    main()
                write.assert_not_called()

    def test_refuses_missing_enterprise_issued_token(self):
        with patch.dict(os.environ, {
            "AIOPS_DEMO_OBSERVED_PROBE_EXPLICIT_WRITE": "YES",
            "AIOPS_DEMO_OBSERVED_ENTERPRISE_HTTPS_ORIGIN": "https://enterprise.example.test",
            "AIOPS_DEMO_OBSERVED_ENTERPRISE_SERVICE_TOKEN": "",
            "AIOPS_DEMO_OBSERVED_AUTHORIZED_TENANT": "tenant-lab",
            "AIOPS_DEMO_OBSERVED_AUTHORIZED_CORE_RUN": "RUN-2222222222222222",
        }):
            with patch("probe_installed_enterprise_observed_https.publish_observed_sources_once") as write:
                with self.assertRaisesRegex(ValueError, "SERVICE_TOKEN"):
                    main()
                write.assert_not_called()


if __name__ == "__main__":
    unittest.main()
