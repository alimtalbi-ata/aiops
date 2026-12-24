# OCI Demo → Enterprise — observed Storage Evidence: execution plan (24 Dec 2026)

## Verified baseline

- Enterprise LAB integration branch: `lab/e17-current-pin-gate-20261220` at merge `d337d601eaed5348c573ed02364cee0217ce210d`.
- Post-merge source POC kit #51582271238: SUCCESS, four active jobs.
- `demo_native_evidence.py` already verifies **eight modeled scenario Runs and 32 model-generated Evidence** through installed GAMMA native endpoints, scoped to a historical signed LAB producer. **This is not an observed Storage Evidence write.**
- `san-sim/storage_play_publication.py` prepares three observed ONTAP packets (BASELINE/DEGRADED/RESTORED) and compares caller-supplied readback content; it explicitly marks persistence, authenticated server readback, and GAMMA readback false.
- `san-sim/OBSERVED_EVIDENCE_INTEGRATION_CONTRACT.md` is the authoritative security boundary. Do not send observed packets via the unauthenticated 64 KiB legacy transport.

## Minimal next implementation (no Enterprise dependency on Demo)

1. **Enterprise-owned receiver discovery.** Inventory existing installed Core/Evidence API handlers, their authentication, tenant and canonical Core Run scope, storage semantics, and GAMMA read API. Reuse an existing authenticated endpoint only if it preserves complete original packet bytes and supports independent retrieval. Otherwise propose a versioned optional backward-compatible receiver contract in Enterprise. Never infer support from a client-side mock.
2. **Fail-closed request contract.** Require authenticated tenant, canonical Core `RUN-...`, scenario, simulator instance, phase, revision, synthetic LAB classification, source contract, source SHA-256 and original bytes; explicitly reject `sim_run_id` as canonical Core Run identity. Set bounded document/batch/decoded sizes before writes. Do not silently truncate base64.
3. **Idempotency and uncertainty.** Key by verified tenant/Core Run/phase/revision/source SHA. Reject key reuse with different content. One write attempt only; timeout becomes UNKNOWN and requires authenticated read-only reconciliation, never an automatic retry.
4. **Readback and UI.** Independently GET all three persisted Evidence records from the Enterprise receiver, re-hash retrieved original bytes, compare identity/provenance and verify tenant/run isolation. GAMMA must retrieve from Enterprise (not from local handoff), display OBSERVED vs MODEL_GENERATED, phase, source, synthetic flag and UNKNOWN/partial states.
5. **Compatibility.** Enterprise OCI must install, run, and upgrade with Demo absent. Demo is an optional client; install/remove does not mutate or redeploy Enterprise services.

## Minimal proof gate

- One signed installed Enterprise receiver + optional ONTAP Demo path-loss play; three observed source packets persisted and authenticated independent readback with SHA-256 equality, GAMMA projection, and canonical Run binding.
- Negative cases: wrong tenant, wrong Core Run, source-byte mutation, oversized packet, conflicting idempotency key, timeout UNKNOWN without retry, Demo uninstall without Enterprise restart.
- Exact-head CI + signed OCI identity and separate receipts for server persistence, readback and GAMMA display. Distinguish model-generated 4-alert ingestion from observed 3-packet persistence.

## Current qualification

**NOT IMPLEMENTED / NOT QUALIFIED:** observed packet authenticated Enterprise persistence and GAMMA readback. This plan introduces no runtime feature and does not authorize production action. No existing CI is to be rerun solely for this documentation change.
