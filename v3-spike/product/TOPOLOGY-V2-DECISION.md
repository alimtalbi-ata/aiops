# PO decision — V3 topology candidate version 2

The bounded, demonstrable POC will reuse the actual nine-service LAB topology.
HITL remains a logical capability embedded in GAMMA, using its private
`gamma-audit:/audit` SQLite store and existing policy/approval boundaries.
Do not invent a separate HITL image, alias a GAMMA image under HITL, or add a
disabled demo image to satisfy the old draft service inventory.

This approves a development direction only. The existing V1 product BOM,
Compose, provenance and release gates are unchanged and must continue to fail
when product evidence is missing. The new JSON is a candidate topology contract,
not a product BOM or deployable Compose. The current GAMMA entrypoint explicitly
requires the synthetic LAB profile, so it cannot be claimed as an enterprise
production entrypoint.

C implementation sequence:
1. Reuse the real nine-service Compose topology, health checks, and dependency
   ordering. Separate the two disposable LAB targets from runtime distribution.
2. Version migration ownership explicitly: application PostgreSQL bootstrap
   scripts, Temporal auto-setup, embedded GAMMA SQLite. Qualify upgrades and
   rollback on persistent stores, not just first initialization. Do not silently
   reinterpret the V1 core-only migration contract.
3. Produce actual immutable image manifests from an authorized durable registry,
   independent registry receipts, source/license binding and external secret
   references; retain a trusted signing identity and independent scan.
4. Qualify normalized Compose, fresh install, restoration and existing
   autonomous/negative/replay journeys at the same candidate SHA.
5. Only after independent D GO, propose a versioned replacement of the V1
   product contract. Never transfer LAB or static PASS to product release.

A/B continue the desktop and multi-domain work. C owns implementation of the
actual product producer; D owns independent evidence. Production remains DENY.
