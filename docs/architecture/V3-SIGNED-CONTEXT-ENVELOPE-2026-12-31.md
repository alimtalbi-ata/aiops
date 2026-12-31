# V3 signed context envelope — reference contract (2026-12-31)

## Purpose and scope

A dependency-free verifier contract binds a context snapshot to a trusted
issuer, tenant, actor, Run, incident, freshness window, anti-replay nonce,
and independently resolved Evidence references. This is not a production
authentication subsystem and is not wired into Portal, Policy, Worker,
Temporal, or Evidence APIs.

## Envelope

The outer object contains exactly key_id, payload, and signature. The payload
contains issuer, tenant_id, actor_id, run_id, incident_id, issued_at,
expires_at, nonce, and a non-empty evidence_refs list of evidence_id/SHA-256
pairs. The payload is canonicalized as UTF-8 JSON with sorted keys and compact
separators. The prototype uses HMAC-SHA256 for a dependency-free contract test.
Production should prefer asymmetric signatures when verifiers must not hold
issuer signing capability, with managed key distribution, rotation, and
revocation.

## Verification

1. Validate exact schemas and canonical serialization.
2. Resolve a server-owned trusted key and bind issuer to key identity.
3. Verify signature with constant-time comparison.
4. Bind tenant and actor to server-derived expected values.
5. Validate Run/incident identifiers and bounded lifetime.
6. Reject expired, future, malformed, or previously consumed nonces.
7. Resolve Evidence IDs through a trusted lookup and verify tenant,
   provenance status, and exact digest.
8. Consume nonce only after all checks pass.

## Not implemented / production prerequisites

Trusted key custody and lifecycle; issuer enrollment; server-side tenant and
actor authorization; durable atomic shared replay storage; Evidence API
integration and signed source provenance; clock synchronization; audit logs;
rate limiting; and operational monitoring. Injected dependencies must never
be sourced from request data. The in-memory nonce set and HMAC helper are
test-only contract facilities.

Every successful result explicitly has production_authorized=false. No LIVE,
Policy, HITL, Worker, remediation, persistence, or UI integration is included.
Missing or unverifiable data is rejected.

## Test command

python -m unittest discover -s v3-spike/vertical -p "test_signed_context_envelope.py" -v

CI, not an unrun local test, is the qualification source.
