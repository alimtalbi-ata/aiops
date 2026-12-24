import base64
import hashlib
import hmac
import json
import unittest
from observed_service_identity import verify_service_token
from observed_scope import AdmissionDenied

SECRET = b"s" * 32
NOW = 100000


def token(claims, secret=SECRET):
    raw = json.dumps(claims, sort_keys=True, separators=(",", ":")).encode()
    payload = base64.urlsafe_b64encode(raw).decode().rstrip("=")
    mac = hmac.new(secret, payload.encode(), hashlib.sha256).digest()
    return payload + "." + base64.urlsafe_b64encode(mac).decode().rstrip("=")


class IdentityTests(unittest.TestCase):
    def claims(self):
        return {"sub": "enterprise-receiver", "tenant_id": "tenant-a",
                "aud": "aiops-observed-evidence", "exp": NOW + 60}

    def test_valid_verified_principal(self):
        principal = verify_service_token(token=token(self.claims()), secret=SECRET, now=NOW)
        self.assertEqual(principal, {"subject": "enterprise-receiver",
                                     "tenant_id": "tenant-a", "verified": True})

    def test_invalid_signature(self):
        with self.assertRaises(AdmissionDenied):
            verify_service_token(token=token(self.claims(), b"x"*32), secret=SECRET, now=NOW)

    def test_expired_wrong_audience_and_excessive_lifetime(self):
        for update in ({"exp": NOW}, {"exp": NOW + 301},
                       {"aud": "other"}, {"exp": True}):
            with self.subTest(update=update):
                with self.assertRaises(AdmissionDenied):
                    verify_service_token(token=token({**self.claims(), **update}),
                                         secret=SECRET, now=NOW)

    def test_untrusted_secret_or_token(self):
        for secret in (None, b"short", "not bytes"):
            with self.assertRaises(AdmissionDenied):
                verify_service_token(token=token(self.claims()), secret=secret, now=NOW)
        with self.assertRaises(AdmissionDenied):
            verify_service_token(token="not-a-token", secret=SECRET, now=NOW)


if __name__ == "__main__":
    unittest.main()
