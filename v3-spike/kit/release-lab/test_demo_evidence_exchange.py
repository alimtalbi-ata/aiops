import unittest
import hashlib
import json
from unittest.mock import Mock
from demo_evidence_exchange import exchange


class ExchangeTests(unittest.TestCase):
    args = ("storage", "RUN-0123456789ABCDEF", "latency_ms", 40, "incident")

    def test_roundtrip(self):
        transport = Mock()
        def submit(item):
            receipt = {"evidence_id": "EVD-123", "payload_hash": hashlib.sha256(
                json.dumps(item["payload"], sort_keys=True, separators=(",", ":")).encode()).hexdigest()}
            transport.read.return_value = {**item, **receipt}
            return receipt
        transport.submit.side_effect = submit
        self.assertTrue(exchange(transport, *self.args)["readback_matches"])
        transport.submit.assert_called_once()
        transport.read.assert_called_once_with("EVD-123")

    def test_invalid_identity_blocks_read(self):
        transport = Mock()
        transport.submit.return_value = {"evidence_id": "../foreign"}
        with self.assertRaises(ValueError):
            exchange(transport, *self.args)
        transport.read.assert_not_called()

    def test_failed_write_not_retried(self):
        transport = Mock()
        transport.submit.side_effect = TimeoutError()
        with self.assertRaises(TimeoutError):
            exchange(transport, *self.args)
        transport.submit.assert_called_once()
        transport.read.assert_not_called()

    def test_invalid_observation_blocks_write(self):
        transport = Mock()
        with self.assertRaises(ValueError):
            exchange(transport, "foreign", *self.args[1:])
        transport.submit.assert_not_called()
