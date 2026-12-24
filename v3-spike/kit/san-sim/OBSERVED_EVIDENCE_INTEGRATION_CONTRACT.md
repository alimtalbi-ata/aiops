# Storage observed Evidence integration — required Enterprise receiver contract

Status: **NOT IMPLEMENTED / NOT QUALIFIED**. This document is a boundary contract, not evidence that Enterprise supports the endpoint.

## Existing, verified behavior

- `storage_play.py` produces three observed ONTAP phases (BASELINE, DEGRADED, RESTORED), retaining the original simulator packet and SHA-256.
- `storage_play_binding.py` validates packet identity, phase progression and synthetic LAB provenance.
- `storage_play_publication.py` prepares three observed Evidence drafts, but **does not persist them**.
- `storage_ingestion_adapter.publish_lab()` invokes the existing canonical Core/Evidence ingestion path for **four model-generated alerts**, not the three observed drafts.
- The legacy Evidence transport (`vertical/bounded_http_transport.py`) is unauthenticated loopback HTTP, with a 65,536-byte JSON request limit and no automatic retry. It is **not** an authenticated multitenant receiver for observed packets.
- A content match against caller-provided objects is **not** an authenticated server or GAMMA readback.

## Required receiver contract before enabling observed publication

1. **Enterprise owns authentication and authorization.** Accept an explicitly scoped credential, bind it to a verified tenant and canonical Core run, and reject cross-tenant/cross-run requests. A simulator `sim_run_id` must never be treated as a Core `run_id`.
2. **Explicit LAB synthetic classification.** Reject requests that omit synthetic provenance, source packet SHA-256, source contract, scenario, simulator instance, phase and revision. Never infer production authorization from this classification.
3. **Immutable source preservation.** Persist all three full original packet bytes (or an immutable, authenticated, content-addressed source object). A digest-only compact preview is insufficient unless the server can retrieve and independently hash the source bytes.
4. **Bounded input.** Define and enforce per-document, per-batch and decoded-packet limits; reject oversized submissions before any write. Do not silently truncate or strip `source_packet_base64`.
5. **Explicit partial-failure semantics.** No implicit retries on timeout or ambiguous acknowledgement. Support an idempotency key derived from verified Core run, tenant, phase, revision and packet SHA; allow authenticated reconciliation of unknown outcomes.
6. **Independent authenticated readback.** Retrieve all three persisted Evidence records through an authenticated, tenant/run-scoped API and compare original source packet digests, provenance, identities and payloads against the validated play receipt. A local handoff echo is not readback.
7. **GAMMA verification.** GAMMA must read the persisted Enterprise records independently and display observed Storage evidence distinctly from model-generated alerts, including source, phase, synthetic label and unknown/partial states.
8. **Core independence.** OCI Demo is an optional client/addon. Do not introduce a runtime dependency, redeployment requirement or implicit configuration change into OCI Enterprise.

## Acceptance checks (strict minimum)

- One real ONTAP path-loss run with three source packets; authenticated tenant/run-bound write and independent readback, including source-byte SHA-256 verification.
- Negative cases: foreign tenant, wrong Core run, mutated source bytes, oversized packet, duplicate/idempotency conflict and timeout with unknown result (no retry).
- GAMMA renders all three observed phases with explicit distinction from four synthetic model alerts.
- Exact commit SHA CI and signed/installable OCI evidence. No qualification based solely on mocked publishers.

## Current decision

**Do not call `post_legacy_evidence_json` for the observed packet handoff and do not mark `observed_drafts_persisted`, `authenticated_server_readback_qualified` or `gamma_readback_qualified` true.** Implement the receiver only after identifying an existing authorized Enterprise contract or agreeing a new backward-compatible Enterprise API. The existing Core remains independently deployable.
