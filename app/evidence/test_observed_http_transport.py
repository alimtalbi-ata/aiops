"""HTTP-level negative cases for optional Enterprise observed Evidence routes.

Uses a temporary FastAPI app; does not mount routes in the production service.
"""
import base64
import hashlib
import hmac
import json
import os
import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from observed_http import router
from observed_scope import AdmissionDenied
from observed_service_identity import verify_service_token

SECRET = "s" * 32
RUN = "RUN-1234567890ABCDEF"
BODY = dict(tenant_id="tenant-a", run_id=RUN, external_id="baseline",
            source_base64="YQ==", source_sha256=hashlib.sha256(b"a").hexdigest(),
            idempotency_key="b" * 64)


def signed(tenant="tenant-a"):
    import time
    claims = dict(sub="enterprise-receiver", tenant_id=tenant,
                  aud="aiops-observed-evidence", exp=int(time.time()) + 60)
    encoded = base64.urlsafe_b64encode(
        json.dumps(claims, sort_keys=True, separators=(",", ":")).encode()
    ).decode().rstrip("=")
    signature = base64.urlsafe_b64encode(
        hmac.new(SECRET.encode(), encoded.encode(), hashlib.sha256).digest()
    ).decode().rstrip("=")
    return "Bearer " + encoded + "." + signature


class HttpBoundaryTests(unittest.TestCase):
    def setUp(self):
        app = FastAPI()
        app.include_router(router)
        self.client = TestClient(app)

    def test_disabled_no_write(self):
        with patch.dict(os.environ, {"AIOPS_OBSERVED_HTTP_ENABLED": "0"}):
            with patch("observed_http.commit_observed_once") as write:
                response = self.client.post("/internal/observed-evidence",
                                            json=BODY, headers={"Authorization": signed()})
                self.assertEqual(response.status_code, 404)
                write.assert_not_called()

    def test_missing_auth_and_bad_signature_never_write(self):
        with patch.dict(os.environ, {"AIOPS_OBSERVED_HTTP_ENABLED": "1",
                                     "AIOPS_OBSERVED_SERVICE_HMAC_SECRET": SECRET}):
            with patch("observed_transaction.admit_observed") as writer:
                self.assertEqual(self.client.post("/internal/observed-evidence",
                                                  json=BODY).status_code, 401)
                self.assertEqual(self.client.post(
                    "/internal/observed-evidence", json=BODY,
                    headers={"Authorization": signed().replace("Bearer ", "Bearer X", 1)}
                ).status_code, 403)
                writer.assert_not_called()

    def test_extra_bearer_credentials_rejected_before_repository(self):
        with patch.dict(os.environ, {"AIOPS_OBSERVED_HTTP_ENABLED": "1",
                                     "AIOPS_OBSERVED_SERVICE_HMAC_SECRET": SECRET}):
            with patch("observed_transaction.admit_observed") as writer:
                response = self.client.post(
                    "/internal/observed-evidence", json=BODY,
                    headers={"Authorization": signed() + " extra"})
                self.assertEqual(response.status_code, 401)
                writer.assert_not_called()

    def test_authenticated_read_serializes_source(self):
        with patch.dict(os.environ, {"AIOPS_OBSERVED_HTTP_ENABLED": "1",
                                     "AIOPS_OBSERVED_SERVICE_HMAC_SECRET": SECRET}):
            with patch("observed_http.read_observed_independently",
                       return_value=dict(source_bytes=b"source", source_sha256="a"*64,
                                         evidence_id="EVD-1")):
                response = self.client.get(
                    f"/internal/observed-evidence/tenant-a/{RUN}/baseline",
                    headers={"Authorization": signed()})
                self.assertEqual(response.status_code, 200)
                self.assertEqual(base64.b64decode(response.json()["source_base64"]), b"source")


if __name__ == "__main__":
    unittest.main()
