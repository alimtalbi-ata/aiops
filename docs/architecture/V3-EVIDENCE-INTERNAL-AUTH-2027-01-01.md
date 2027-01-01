# V3 Evidence internal authentication boundary

Status: isolated hardening proposal; synthetic and internal service access only.

## Changes

- The Evidence API now requires the configured `AIOPS_INTERNAL_TOKEN` (falling back to `AIOPS_ADMIN_TOKEN`) as a Bearer token on search, create, and read-by-ID routes.
- Missing server-side token configuration fails closed with HTTP 503; missing, malformed, or incorrect credentials return HTTP 401.
- `/health` remains unauthenticated for container health checks and exposes no evidence content.
- Compose injects the existing internal token into the Evidence service. Worker already sends this token through the shared HTTP client; Copilot's shared client also reads it from its environment.
- Search limit is constrained to 1–500.

## Explicit limitations

This is a shared-secret service boundary, not per-service identity or mTLS. Any workload possessing the shared token can still access the complete Evidence collection. The current schema still has no authoritative tenant column or tenant ACL, and this change does not add one. Run/incident binding remains encoded in JSON provenance/payload, not a separately authorized relational scope. Payload hashing remains unchanged and does not authenticate the complete Evidence envelope or its producer.

Consequently this change does not qualify multi-tenant isolation, source authenticity, signed provenance, Evidence resolution for the #1204 verifier, or production authorization. Keep #1200/#1204 DEMO-only and `production_authorized=false`.

## Qualification

The dedicated workflow tests the auth decision function and verifies rejection occurs before database access. It does not exercise a live PostgreSQL deployment, container network, service-to-service credential rotation, or tenant isolation.
