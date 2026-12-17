import io
import json
import unittest
from unittest.mock import Mock
from dual_model_advisory import e34_system
from novashop_e34_warmup import MODELS, request_for, warm


class WarmupTest(unittest.TestCase):
    def test_instruction_only(self):
        for role,model in MODELS.items():
            body = json.loads(request_for(role, 18123).data)
            self.assertEqual(body["model"], model)
            self.assertEqual(body["max_tokens"], 1)
            self.assertEqual(body["messages"][0], dict(role="system",content=e34_system(role)))
            self.assertEqual(body["messages"][1]["content"], "Warm-up only. No observation or candidate supplied.")
            self.assertNotIn("response_format",body)

    def test_reject_foreign_endpoint(self):
        for port in ("example.org", "1000", "99999", "1234/other"):
            with self.assertRaises(ValueError):
                request_for("ANALYST",port)

    def test_no_response_or_retry(self):
        client = Mock()
        client.open.return_value = io.BytesIO(json.dumps(dict(model=MODELS["CRITIC"],choices=["ignored"])).encode())
        receipt = warm("CRITIC", 18123, client)
        self.assertNotIn("ignored",json.dumps(receipt))
        self.assertIs(receipt["used_for_review"],False)
        client.open.assert_called_once()

    def test_wrong_model(self):
        client = Mock()
        client.open.return_value = io.BytesIO(b'{"model":"other","choices":[{}]}')
        with self.assertRaises(ValueError):
            warm("CRITIC", 18123, client)
        client.open.assert_called_once()
