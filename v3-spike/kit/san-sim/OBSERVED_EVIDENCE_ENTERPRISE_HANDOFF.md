# Observed Storage Evidence — Enterprise handoff contract (2026-12-24)

## Verified implementation and scope

The ONTAP `storage.block.ontap.path-loss` play produces three *observed* Evidence drafts, ordered BASELINE, DEGRADED, RESTORED. `storage_play_binding.py` validates the source packet, digest, phase order and LAB classification. `storage_play_publication.py` prepares original packets and `submit_observed_evidence_once` performs **one call per phase** to an explicitly injected submit callback, then an independent readback callback. It checks the exact `evidence_id` ↔ `external_id` mapping and original source payload. An uncertain write terminates without retry; the caller must reconcile it.

This is **callback-level content qualification**, not Enterprise persistence or authorization. The result explicitly reports `authenticated_server_readback_qualified=false`, `tenant_acl_qualified=false`, `gamma_readback_qualified=false`, and `production_authorized=false`. The latter flag describes the synthetic LAB observations, not the general Enterprise deployment policy.

## API boundary actually inspected

`v3-spike/vertical/bounded_http_transport.py` exposes `post_legacy_evidence_json(port, body)` for unauthenticated loopback `POST /api/evidence`, plus `get_ingestion_evidence(port, run_id)` for unauthenticated loopback `GET /api/evidence?run_id=...&limit=20`. Both are bounded to 64 KiB and do **not** establish tenant authorization. This route must **not** be silently reused as an authenticated Enterprise Evidence contract.

`v3-spike/kit/san-sim/storage_ingestion_adapter.py` uses the canonical synthetic Core→Evidence path for **four model-generated alerts**. That is a different proof class and does not persist the three observed drafts. No tenant-scoped authenticated Evidence write/readback contract has been verified in this branch.

## Required next implementation, without modifying Enterprise core

1. Identify and verify the actual Enterprise Evidence write and readback API, its authentication, tenant and run scope, allowed payload schema, response IDs and idempotency/reconciliation behavior. Do not invent endpoint names or silently downgrade to the legacy loopback route.
2. Implement a separate optional Demo-side adapter using the existing `submit_observed_evidence_once` callbacks. Inject the authorized transport; do not hardcode secrets, open an external listener or require core redeployment.
3. Prove negative tenant/run isolation and authentication failures; one attempt per observed draft; no retry on timeout; persisted `evidence_id` ↔ `external_id` identity and full packet SHA-256 on independent authenticated readback.
4. Only then verify GAMMA visibility using real run-scoped reads. Do not claim GAMMA, Verify or production qualification from offline callback tests.

## CI evidence

- Exact PR head `026977bb2f415f0142c40f14bee80de7e90122f3`: [focused observed Evidence tests SUCCESS](https://github.com/alimtalbi-ata/aiops/actions/runs/51579897494), [quality gates SUCCESS](https://github.com/alimtalbi-ata/aiops/actions/runs/51579897295).
- [Source POC kit static](https://github.com/alimtalbi-ata/aiops/actions/runs/51579897285) was still in progress at the last inspection. These previous-head results do not qualify a later commit.

The optional Demo OCI remains independent of the Enterprise OCI. Keep PR #1165 draft until the authenticated boundary and integration evidence exist.

## Fail-closed deployment gate

Until an authenticated, tenant-scoped Evidence API is proven, do **not** configure the legacy `post_legacy_evidence_json` callback as an Enterprise publisher. The optional Demo addon must stay deployable without automatic Evidence writes. A successful callback unit test does not authorize network publication. When a write times out, reconcile using the server's own authenticated read API and stable external identity before any operator-initiated retry; never automatically repeat it. Preserve all three original observed packets and their SHA-256, with no lossy substitution by the compact preview.

## 24 December follow-up — legacy wire-size regression

The legacy Evidence writer serializes each request using `json.dumps(body, allow_nan=False).encode("utf-8")` with **default JSON separators**. The Demo preflight now uses that exact encoding; compact JSON previously understated the actual wire size. Commit `f14d0be` corrects the bound, `c1ad7b9` tests the compact-versus-wire 65,536-byte boundary, and `74914784` proves an oversized request triggers **zero submit and zero readback callbacks**.

At head `74914784a2066bf92fce3de0ede93445e12dbb08`, [focused tests #51586323450](https://github.com/alimtalbi-ata/aiops/actions/runs/51586323450) are **SUCCESS**. [Quality gates #51586323340](https://github.com/alimtalbi-ata/aiops/actions/runs/51586323340) and [Source POC kit #51586323387](https://github.com/alimtalbi-ata/aiops/actions/runs/51586323387) were **QUEUED** when recorded; these are not PASS claims. This regression protects the existing LAB boundary only and does not qualify an Enterprise API.
