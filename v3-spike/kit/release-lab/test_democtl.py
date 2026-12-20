import unittest
from unittest.mock import Mock, patch
import democtl


class DemoControllerTests(unittest.TestCase):
    def test_inventory(self):
        result = democtl.inventory()
        self.assertEqual(sum(m["images"] for m in result["modules"].values()), 11)
        self.assertFalse(result["production_authorized"])
        self.assertFalse(result["enterprise_interop_qualified"])

    def test_status_scoped(self):
        for module, data in democtl.MODULES.items():
            runner = Mock()
            runner.return_value.stdout = '{"State":"running"}\n'
            result = democtl.status(module, runner)
            runner.assert_called_once_with(
                ["docker", "ps", "-a", "--filter",
                 "label=com.docker.compose.project=" + data["project"],
                 "--format", "{{json .}}"], check=True,
                capture_output=True, text=True)
            self.assertEqual(result["containers"], [{"State": "running"}])

    @patch("novashop_demo_layout.prepare")
    def test_prepare_delegates_to_authenticated_layout(self, prepare):
        prepare.return_value = {"signed_archive_verified": True}
        args = ("bundle", "destination", "source", "producer", "key")
        self.assertEqual(democtl.prepare_novashop(*args), prepare.return_value)
        prepare.assert_called_once_with(*args)

    @patch("novashop_demo_layout.prepare", side_effect=ValueError("signature"))
    def test_prepare_rejects_invalid_signature(self, prepare):
        with self.assertRaisesRegex(ValueError, "signature"):
            democtl.prepare_novashop("bundle", "destination", "source", "producer", "key")

    def test_unknown_module_rejected_before_docker(self):
        runner = Mock()
        with self.assertRaises(KeyError):
            democtl.status("enterprise", runner)
        runner.assert_not_called()


if __name__ == "__main__":
    unittest.main()
