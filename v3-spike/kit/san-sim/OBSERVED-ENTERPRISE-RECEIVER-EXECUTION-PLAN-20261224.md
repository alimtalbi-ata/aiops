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

## Implemented optional Demo client (24 December 2026)

- `observed_receiver_preflight.py`: fail-closed source packet SHA-256, bounds, synthetic ONTAP provenance, phase/revision, canonical Core Run and tenant preflight. The source-play entry point revalidates the original three-phase ONTAP receipt.
- `observed_enterprise_exchange.py`: explicit injected adapter with `authorize`, `submit` and `read` methods. No assumed URL, token, Enterprise receiver implementation or credential bypass. One submission attempt per phase; ambiguous acknowledgement, timeout or post-write readback mismatch becomes `UnknownPublicationOutcome` and must be reconciled, never automatically retried.
- `test_observed_enterprise_exchange.py`: in-memory adapter fixture exercises three submissions, authorization refusal, source mutation, timeout, invalid acknowledgement and readback tampering. It is **not** a server-side authentication or durability test.
- Exact-head focused CI `3ff230565d9ed19e57a2a4432f24ae2dde7391b1` SUCCESS: https://github.com/alimtalbi-ata/aiops/actions/runs/51589113427. General quality and static workflows were still queued when this receipt was recorded. Later commits require their own exact-head validation.

**Unqualified boundaries:** no concrete Enterprise authenticated adapter, server-side tenant ownership, durable source-byte persistence, authenticated server readback, GAMMA projection or signed OCI installation. Do not mark any of those qualified based on the injected in-memory adapter.

## Optional Demo packaging integration

The Demo LAB addon packaging workflow now copies `observed_receiver_preflight.py` and `observed_enterprise_exchange.py` into the optional signed addon source bundle, along with their two focused test modules, and runs both suites during package creation. This changes **only** `.github/workflows/v3-demo-lab-addon.yml`; the Enterprise OCI manifest and services remain untouched. This does **not** make an Enterprise receiver available: the client still requires an explicitly provided authenticated adapter and cannot publish without one.

Packaging commit `d437923df9413e5ca7fd22e7a93269382822b17a` is not a signed package receipt; require a successful exact-head Demo addon build, signature verification, installation and the separate server/GAMMA evidence gates before claiming deployment qualification.

## Exact-head Demo addon build receipt — 24 December 2026

- Source HEAD `e2228ecad19dab79fdf30961e99baa6bff6308a3`.
- Demo addon run https://github.com/alimtalbi-ata/aiops/actions/runs/51594433494 **SUCCESS**, five jobs: `package`, `receiver`, `storage-enterprise-core-evidence`, `storage-gamma-contract`, `novashop-isolated` all SUCCESS.
- Quality gates https://github.com/alimtalbi-ata/aiops/actions/runs/51594440932 **SUCCESS** and source kit static https://github.com/alimtalbi-ata/aiops/actions/runs/51594440925 **SUCCESS**, same HEAD.
- This qualifies the optional Demo addon workflow's tested packaging scope, **not** authenticated observed Storage packet persistence into a deployed Enterprise receiver, independent Enterprise server readback, or installed GAMMA projection. Do not equate the job name `storage-enterprise-core-evidence` with these unimplemented gates.


### Demo HTTPS adapter qualification — 25 December 2026

- Exact head `c1f25347397e392ae1dc1fe640bf18a79c836bcd`: [focused observed receiver tests #51814607739 — SUCCESS](https://github.com/alimtalbi-ata/aiops/actions/runs/51814607739); [AIOps quality gates #51814612998 — SUCCESS](https://github.com/alimtalbi-ata/aiops/actions/runs/51814612998).
- Added optional `observed_enterprise_http_adapter.py` and isolated `test_observed_enterprise_http_adapter.py`: explicit HTTPS origin and Bearer credential, bounded request timeout, one POST per packet, exact-byte GET verification, and read-only reconciliation after restart when the original source items are explicitly supplied. Server-side tenant/Core Run authorization remains exclusively an Enterprise responsibility; the adapter's local `authorize` is a configuration preflight, **not server authorization**.
- Corrected workflow YAML paths at `af702568` and literal Python newline escapes at `c1f25347`; prior failed runs do not establish product qualification.
- **Outstanding:** CI-proven installed OCI Demo to OCI Enterprise integration using the actual original three ONTAP source packets; independent server authorization and credential provisioning in the target deployment; GAMMA projection. Full Demo LAB addon run #51814607740 was still in progress at this documentation point.


### Exact-head Demo addon receipt — 25 December 2026

- Head `568e786f2bbd7e9b76bcb64b719b11563b0d12c6`: [focused HTTP adapter/preflight #51815125496 — SUCCESS](https://github.com/alimtalbi-ata/aiops/actions/runs/51815125496), [Demo LAB offline addon #51815125548 — SUCCESS](https://github.com/alimtalbi-ata/aiops/actions/runs/51815125548), [quality gates #51815131713 — SUCCESS](https://github.com/alimtalbi-ata/aiops/actions/runs/51815131713). Source POC static #51815131785 was still running when recorded.
- HTTP adapter now rejects malformed write acknowledgements and verifies the local original-source SHA256 before reconciling a remote GET; the focused suite covers HTTPS requirement, one POST, exact source bytes, restart read-only reconciliation and tampered readback.
- These receipts do **not** prove actual installed Enterprise-to-Demo connectivity, source-play ONTAP 3-packet end-to-end admission, GAMMA projection or production credential provisioning. The Demo addon remains optional and does not change Enterprise deployment.


### Original ONTAP source-play HTTP mapping — focused CI receipt

- Exact head `03dae86b2ff6c76a139e699016ecd554764f5490`: [focused preflight and original three-packet HTTP exchange #51815823012 — SUCCESS](https://github.com/alimtalbi-ata/aiops/actions/runs/51815823012), [quality gates #51815828208 — SUCCESS](https://github.com/alimtalbi-ata/aiops/actions/runs/51815828208).
- The new `test_observed_enterprise_http_exchange.py` feeds the actual three source-play ONTAP packets through the concrete HTTPS adapter against a deterministic mocked HTTP server: 3 POST, 3 GET, then after a fresh adapter instance 3 GET and zero additional POST. The mock verifies SHA-256 and exact packet source bytes; it does not exercise Enterprise server-side authentication or database persistence.
- Remaining acceptance: installed Enterprise OCI Evidence API with dedicated reader/writer DB roles, signed service identity and server-owned tenant/Core Run mapping, plus GAMMA readback. Do not mark the optional Demo addon production-integrated based on this mocked HTTP receipt.
