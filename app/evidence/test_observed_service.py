import base64
import hashlib
import hmac
import json
import unittest
from unittest.mock import patch
from observed_service import admit_observed, read_observed
from observed_scope import AdmissionDenied

SECRET = b"s" * 32
NOW = 100000
RUN = "RUN-1234567890ABCDEF"


def token(tenant="tenant-a"):
    claims = {"sub": "enterprise-receiver", "tenant_id": tenant,
              "aud": "aiops-observed-evidence", "exp": NOW + 60}
    raw = json.dumps(claims, sort_keys=True, separators=(",", ":")).encode()
    payload = base64.urlsafe_b64encode(raw).decode().rstrip("=")
    sig = base64.urlsafe_b64encode(
        hmac.new(SECRET, payload.encode(), hashlib.sha256).digest()
    ).decode().rstrip("=")
    return payload + "." + sig


class ServiceBoundaryTests(unittest.TestCase):
    def test_signed_write_passes_verified_server_principal(self):
        with patch("observed_service.write_observed_once", return_value={"inserted": True}) as writer:
            result = admit_observed(
                token=token(), server_secret=SECRET, conn=object(),
                tenant_id="tenant-a", run_id=RUN, external_id="baseline",
                source_base64="YQ==", source_sha256="a"*64,
                idempotency_key="b"*64, evidence_id="EVD-1", now=NOW)
            self.assertTrue(result["inserted"])
            self.assertEqual(writer.call_args.kwargs["principal"],
                             {"subject": "enterprise-receiver",
                              "tenant_id": "tenant-a", "verified": True})

    def test_invalid_signature_never_reaches_database(self):
        with patch("observed_service.write_observed_once") as writer:
            with self.assertRaises(AdmissionDenied):
                admit_observed(
                    token=token(), server_secret=b"x"*32, conn=object(),
                    tenant_id="tenant-a", run_id=RUN, external_id="baseline",
                    source_base64="YQ==", source_sha256="a"*64,
                    idempotency_key="b"*64, evidence_id="EVD-1", now=NOW)
            writer.assert_not_called()

    def test_signed_read_uses_verified_principal(self):
        with patch("observed_service.read_observed_for_principal", return_value=None) as reader:
            self.assertIsNone(read_observed(
                token=token(), server_secret=SECRET, conn=object(),
                tenant_id="tenant-a", run_id=RUN, external_id="baseline", now=NOW))
            self.assertTrue(reader.call_args.kwargs["principal"]["verified"])


if __name__ == "__main__":
    unittest.main()
