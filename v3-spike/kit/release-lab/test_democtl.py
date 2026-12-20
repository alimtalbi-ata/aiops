import unittest
from unittest.mock import Mock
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

    def test_unknown_module_rejected_before_docker(self):
        runner = Mock()
        with self.assertRaises(KeyError):
            democtl.status("enterprise", runner)
        runner.assert_not_called()


if __name__ == "__main__":
    unittest.main()
