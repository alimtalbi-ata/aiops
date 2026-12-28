import unittest
from unittest.mock import patch, call
import e36_backend as lab


@patch("e36_backend.time.sleep")
@patch("e36_backend.docker")
@patch("e36_backend.probe")
class BackendTests(unittest.TestCase):
    good = dict(dns="OK", tcp="OK", gamma=200, relay=200, items=2, relay_items=2,
                runtime=True, dgx=True, qwen=True)

    def test_connect(self, probe, docker, sleep):
        probe.return_value = self.good
        lab.apply("candidate", "network", False)
        docker.assert_called_once_with("network", "connect", "network", "candidate")

    def test_rollback(self, probe, docker, sleep):
        for fault in [dict(dgx=False), dict(qwen=False), dict(runtime=False),
                      dict(gamma=503), dict(relay=403), dict(relay_items=1)]:
            docker.reset_mock()
            probe.side_effect = [self.good] + [dict(self.good, **fault)] * 3
            with self.assertRaises(RuntimeError):
                lab.apply("candidate", "net", False)
            self.assertEqual(docker.call_args_list, [call("network", "connect", "net", "candidate"),
                                                     call("network", "disconnect", "net", "candidate")])

    def test_existing_link_retained(self, probe, docker, sleep):
        probe.side_effect = [self.good, TimeoutError()]
        with self.assertRaises(TimeoutError):
            lab.apply("candidate", "net", True)
        docker.assert_not_called()

    def test_reference_required(self, probe, docker, sleep):
        probe.return_value = {}
        with self.assertRaises(RuntimeError):
            lab.apply("candidate", "net", False)
        docker.assert_not_called()
