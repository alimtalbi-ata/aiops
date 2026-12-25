"""Focused optional HTTPS adapter tests; no external network."""
import base64
import hashlib
import json
import unittest
from unittest.mock import patch
from observed_enterprise_http_adapter import EnterpriseObservedHTTPAdapter

RAW = b'{"phase":"BASELINE","source":"synthetic"}'
ITEM = {"external_id":"source-1","payload":{"source_packet_base64":base64.b64encode(RAW).decode(),
        "input_sha256":hashlib.sha256(RAW).hexdigest()}}


class Reply:
    status = 200
    def __init__(self, value):
        self.value = value
    def __enter__(self):
        return self
    def __exit__(self, *args):
        return False
    def read(self, n):
        return json.dumps(self.value).encode()


class HTTPAdapterTests(unittest.TestCase):
    def adapter(self, **kw):
        return EnterpriseObservedHTTPAdapter(base_url="https://enterprise.example",
            bearer_token="fixture-token", **kw)

    def test_https_required(self):
        with self.assertRaises(ValueError):
            EnterpriseObservedHTTPAdapter(base_url="http://enterprise.example",bearer_token="x")

    def test_one_write_and_original_byte_readback(self):
        seen = []
        def server(req, timeout):
            seen.append(req.get_method())
            if req.get_method() == "POST":
                body = json.loads(req.data)
                self.assertEqual(base64.b64decode(body["source_base64"]), RAW)
                return Reply({"evidence_id":"EVD-1","inserted":True})
            return Reply({"tenant_id":"tenant","run_id":"RUN-1234567890ABCDEF",
                "external_id":"source-1","source_base64":base64.b64encode(RAW).decode(),
                "source_sha256":hashlib.sha256(RAW).hexdigest()})
        with patch("observed_enterprise_http_adapter.request.urlopen",side_effect=server):
            adapter=self.adapter()
            ack=adapter.submit("tenant","RUN-1234567890ABCDEF","a"*64,ITEM)
            self.assertEqual(ack["source_sha256"],ITEM["payload"]["input_sha256"])
            self.assertEqual(adapter.read("tenant","RUN-1234567890ABCDEF","source-1"),ITEM)
            restarted=self.adapter(source_items=[ITEM])
            self.assertEqual(restarted.read("tenant","RUN-1234567890ABCDEF","source-1"),ITEM)
        self.assertEqual(seen,["POST","GET","GET"])

    def test_uncertain_network_write_is_not_retried(self):
        with patch("observed_enterprise_http_adapter.request.urlopen",
                   side_effect=TimeoutError("unknown commit")) as http:
            with self.assertRaises(TimeoutError):
                self.adapter().submit("tenant", "RUN-1234567890ABCDEF", "a"*64, ITEM)
            self.assertEqual(http.call_count, 1)

    def test_malformed_write_ack_is_rejected(self):
        with patch("observed_enterprise_http_adapter.request.urlopen",
                   return_value=Reply({"evidence_id": "EVD-1", "inserted": 1})):
            with self.assertRaisesRegex(ValueError, "unverified Enterprise write response"):
                self.adapter().submit("tenant", "RUN-1234567890ABCDEF", "a"*64, ITEM)

    def test_restart_binding_with_bad_local_digest_is_rejected(self):
        bad = json.loads(json.dumps(ITEM))
        bad["payload"]["input_sha256"] = "0"*64
        with patch("observed_enterprise_http_adapter.request.urlopen",
                   return_value=Reply({"tenant_id":"tenant","run_id":"RUN-1234567890ABCDEF",
                       "external_id":"source-1","source_base64":base64.b64encode(RAW).decode(),
                       "source_sha256":hashlib.sha256(RAW).hexdigest()})):
            with self.assertRaisesRegex(ValueError, "local original source binding digest mismatch"):
                self.adapter(source_items=[bad]).read("tenant", "RUN-1234567890ABCDEF", "source-1")

    def test_tampered_readback_rejected(self):
        with patch("observed_enterprise_http_adapter.request.urlopen",
                   return_value=Reply({"tenant_id":"tenant","run_id":"RUN-1234567890ABCDEF",
                       "external_id":"source-1","source_base64":base64.b64encode(b"tampered").decode(),
                       "source_sha256":hashlib.sha256(RAW).hexdigest()})):
            with self.assertRaisesRegex(ValueError,"readback mismatch"):
                self.adapter(source_items=[ITEM]).read("tenant","RUN-1234567890ABCDEF","source-1")

if __name__ == "__main__":
    unittest.main()
