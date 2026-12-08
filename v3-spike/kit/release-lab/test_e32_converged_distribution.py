"""Only convergence of the signed 17-role distribution, with no Docker build."""
import importlib
import json
from pathlib import Path
import tempfile
import unittest
from oci_transport import ENTERPRISE_CONSOLE_SERVICES, merge_enterprise_console
from distribution_manifest import create, verify, ENTERPRISE_CONSOLE_CLASSIFICATION
from test_oci_transport import TransportTests


class ConvergedDistribution(unittest.TestCase):
    def test_exact_inventory(self):
        self.assertEqual(len(ENTERPRISE_CONSOLE_SERVICES),17)
        self.assertEqual(ENTERPRISE_CONSOLE_SERVICES,set(
            "core twin evidence policy worker gamma postgres temporal temporal-postgres "
            "e17-target capacity-client enterprise-owner enterprise-browser temporal-ui "
            "prometheus grafana alertmanager".split()))

    def test_existing_addon_source_assets_are_complete(self):
        addon=importlib.import_module("assemble-console-addon")
        self.assertEqual(set(addon.IMAGES),{"temporal-ui","prometheus","grafana","alertmanager"})
        for name in addon.ASSETS:
            self.assertEqual(len(addon.digest(addon.KIT/name)),64)
        self.assertEqual(set(addon.overlay()["services"]),set(addon.IMAGES))

    def test_producer_entrypoints_present_and_use_same_checkout(self):
        kit=Path(__file__).resolve().parent.parent
        for rel in ("release-lab/console-release-ci.sh","release-lab/enterprise-console-appliances.sh",
                    "release-lab/enterprise_oci_campaign.sh","compose.enterprise-proxy-lab.yml",
                    "compose.gamma-history-lab.yml","enterprise-proxy-client-lab.Dockerfile",
                    "Dockerfile.enterprise-proxy-browser","capacity-client-lab.Dockerfile"):
            self.assertTrue((kit/rel).is_file(),rel)
        text=(kit/"release-lab/console-release-ci.sh").read_text()
        self.assertIn('test "$(git rev-parse HEAD)" = "$GITHUB_SHA"',text)
        self.assertIn("archive/v3-e32-central-native-confirmation-20261208",text)
