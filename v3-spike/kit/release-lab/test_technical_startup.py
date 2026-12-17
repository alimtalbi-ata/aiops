import subprocess
import unittest
from unittest.mock import Mock, call
from technical_startup import UP, category, start


class StartupTest(unittest.TestCase):
    def test_order_and_full_gate(self):
        run, receipt = Mock(), {}
        start(run, receipt)
        self.assertEqual(run.call_args_list, [call(*UP, "grafana"), call(*UP)])
        self.assertEqual(receipt, {"phase":"READY"})

    def test_redacted_failure_without_retry(self):
        err = subprocess.CalledProcessError(1, ["compose"], stderr=b"private-marker: error mounting /example")
        for stage, effects in (("GRAFANA", [err]), ("FULL", [b"", err])):
            run, receipt = Mock(side_effect=effects), {}
            with self.assertRaises(subprocess.CalledProcessError):
                start(run, receipt)
            self.assertEqual(run.call_count, len(effects))
            self.assertEqual(receipt, {"phase":stage, "category":"MOUNT"})

    def test_timeout(self):
        receipt = {}
        with self.assertRaises(subprocess.TimeoutExpired):
            start(Mock(side_effect=subprocess.TimeoutExpired("compose", 1)), receipt)
        self.assertEqual(receipt, {"phase":"GRAFANA", "category":"TIMEOUT"})

    def test_only_fixed_categories(self):
        for text, expected in ((None,"UNAVAILABLE"), ("private-marker","OTHER"),
                               ("address already in use","PORT_BUSY"), ("permission denied","PERMISSION"),
                               ("no space left on device","STORAGE_FULL"), ("unhealthy","UNHEALTHY"),
                               ("OCI runtime create failed","CONTAINER_INIT")):
            self.assertEqual(category(text), expected)
