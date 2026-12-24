"""Enterprise-only signed service identity verification for observed Evidence.

The signing key must be provisioned by Enterprise secret management and never
accepted from an HTTP request. This module does not expose an endpoint.
Token format: base64url(canonical JSON payload).base64url(HMAC-SHA256).
"""
import base64
import hashlib
import hmac
import json
import time
from observed_scope import AdmissionDenied


def _decode(value):
    if not isinstance(value, str) or not value or len(value) > 4096:
        raise AdmissionDenied("invalid service token")
    try:
        return base64.b64decode(value + "=" * (-len(value) % 4),
                                altchars=b"-_", validate=True)
    except (ValueError, Exception) as exc:
        raise AdmissionDenied("invalid service token encoding") from exc


def verify_service_token(*, token, secret, now=None):
    if not isinstance(secret, bytes) or len(secret) < 32:
        raise AdmissionDenied("server signing secret unavailable")
    if not isinstance(token, str) or len(token) > 8192 or token.count(".") != 1:
        raise AdmissionDenied("invalid service token")
    encoded, signature = token.split(".", 1)
    raw = _decode(encoded)
    supplied = _decode(signature)
    expected = hmac.new(secret, encoded.encode("ascii"), hashlib.sha256).digest()
    if not hmac.compare_digest(supplied, expected):
        raise AdmissionDenied("invalid service signature")
    try:
        claims = json.loads(raw)
    except (ValueError, UnicodeDecodeError) as exc:
        raise AdmissionDenied("invalid service claims") from exc
    if not isinstance(claims, dict) or set(claims) != {"sub", "tenant_id", "exp", "aud"}:
        raise AdmissionDenied("invalid service claim shape")
    subject, tenant, exp, audience = (claims[k] for k in ("sub","tenant_id","exp","aud"))
    if not isinstance(subject, str) or not 1 <= len(subject) <= 128:
        raise AdmissionDenied("invalid service subject")
    if not isinstance(tenant, str) or not 1 <= len(tenant) <= 64:
        raise AdmissionDenied("invalid service tenant")
    if audience != "aiops-observed-evidence":
        raise AdmissionDenied("invalid service audience")
    current = int(time.time()) if now is None else now
    if type(exp) is not int or type(current) is not int or not current < exp <= current + 300:
        raise AdmissionDenied("expired or excessive service token lifetime")
    return {"subject": subject, "tenant_id": tenant, "verified": True}
