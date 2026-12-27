import os
import unittest
from unittest.mock import patch
from fastapi import HTTPException
from observed_http import _credentials, publish_observed, get_observed, ObservedInput
from test_observed_http_transport import signed


class ObservedHttpTests(unittest.TestCase):
    def setUp(self):
        self.payload = ObservedInput(
            tenant_id="tenant-a", run_id="RUN-1234567890ABCDEF",
            external_id="baseline", source_base64="YQ==",
            source_sha256="a"*64, idempotency_key="b"*64)

    def test_disabled_returns_404_before_database(self):
        with patch.dict(os.environ, {"AIOPS_OBSERVED_HTTP_ENABLED": "0"}):
            with patch("observed_http.commit_observed_once") as write:
                with self.assertRaises(HTTPException) as ctx:
                    publish_observed(self.payload, authorization="Bearer invalid")
                self.assertEqual(ctx.exception.status_code, 404)
                write.assert_not_called()

    def test_missing_secret_or_bearer_denied(self):
        with patch.dict(os.environ, {"AIOPS_OBSERVED_HTTP_ENABLED": "1"}, clear=True):
            with self.assertRaises(HTTPException) as ctx:
                publish_observed(self.payload, authorization="Bearer anything")
            self.assertEqual(ctx.exception.status_code, 503)
        with patch.dict(os.environ, {"AIOPS_OBSERVED_HTTP_ENABLED": "1",
                                     "AIOPS_OBSERVED_SERVICE_HMAC_SECRET": "s"*32}):
            with self.assertRaises(HTTPException) as ctx:
                publish_observed(self.payload, authorization=None)
            self.assertEqual(ctx.exception.status_code, 401)

    def test_readback_serializes_exact_bytes(self):
        with patch.dict(os.environ, {"AIOPS_OBSERVED_HTTP_ENABLED": "1",
                                     "AIOPS_OBSERVED_SERVICE_HMAC_SECRET": "s"*32}):
            with patch("observed_http.read_observed_independently",
                       return_value={"source_bytes": b"original",
                                     "source_sha256": "a"*64, "evidence_id": "EVD-1"}):
                result = get_observed("tenant-a", "RUN-1234567890ABCDEF",
                                      "baseline", authorization=signed())
                self.assertEqual(result["source_base64"], "b3JpZ2luYWw=")
                self.assertNotIn("source_bytes", result)


if __name__ == "__main__":
    unittest.main()
