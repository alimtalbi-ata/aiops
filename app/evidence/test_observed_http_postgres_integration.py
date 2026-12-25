"""Optional HTTP router against ephemeral PostgreSQL; never mounted in Enterprise."""
import base64
import hashlib
import hmac
import json
import os
import time
import unittest

from fastapi import FastAPI
from fastapi.testclient import TestClient
from observed_http import router

RUN = "RUN-ABCDEF0123456789"
TENANT = "observed-ci"
RAW = b'{"phase":"DEGRADED","source":"synthetic"}'
SECRET = "ci-only-signing-secret-not-for-deployment-0001"


def bearer(tenant=TENANT):
    claims = {"sub": "ci-receiver", "tenant_id": tenant,
              "aud": "aiops-observed-evidence", "exp": int(time.time()) + 60}
    raw = json.dumps(claims, sort_keys=True, separators=(",", ":")).encode()
    encoded = base64.urlsafe_b64encode(raw).decode().rstrip("=")
    mac = hmac.new(SECRET.encode(), encoded.encode(), hashlib.sha256).digest()
    return "Bearer " + encoded + "." + base64.urlsafe_b64encode(mac).decode().rstrip("=")


class HttpPostgresIntegration(unittest.TestCase):
    def test_signed_write_commit_and_independent_http_read(self):
        app = FastAPI()
        app.include_router(router)
        client = TestClient(app)
        url = "/internal/observed-evidence"
        body = {"tenant_id": TENANT, "run_id": RUN, "external_id": "http-degraded",
                "source_base64": base64.b64encode(RAW).decode(),
                "source_sha256": hashlib.sha256(RAW).hexdigest(),
                "idempotency_key": hashlib.sha256(b"ci-http-degraded").hexdigest()}
        from unittest.mock import patch
        with patch.dict(os.environ, {"AIOPS_OBSERVED_HTTP_ENABLED": "1",
                                     "AIOPS_OBSERVED_SERVICE_HMAC_SECRET": SECRET}):
            unauthorized = client.post(url, json=body)
            self.assertEqual(unauthorized.status_code, 401)
            foreign = client.post(url, json=body, headers={"Authorization": bearer("foreign")})
            self.assertEqual(foreign.status_code, 403)
            foreign_read = client.get(
                f"{url}/{TENANT}/{RUN}/http-degraded",
                headers={"Authorization": bearer("foreign")})
            self.assertEqual(foreign_read.status_code, 403)
            malformed = client.post(
                url, json=body, headers={"Authorization": bearer() + " extra"})
            self.assertEqual(malformed.status_code, 401)
            created = client.post(url, json=body, headers={"Authorization": bearer()})
            self.assertEqual(created.status_code, 200, created.text)
            self.assertTrue(created.json()["inserted"])
            read_url = f"{url}/{TENANT}/{RUN}/http-degraded"
            result = client.get(read_url, headers={"Authorization": bearer()})
            self.assertEqual(result.status_code, 200, result.text)
            self.assertEqual(base64.b64decode(result.json()["source_base64"]), RAW)
            replay = client.post(url, json=body, headers={"Authorization": bearer()})
            self.assertEqual(replay.status_code, 200, replay.text)
            self.assertFalse(replay.json()["inserted"])
            conflict = client.post(url, json={**body, "external_id": "different"},
                                   headers={"Authorization": bearer()})
            self.assertEqual(conflict.status_code, 409, conflict.text)


if __name__ == "__main__":
    unittest.main()
