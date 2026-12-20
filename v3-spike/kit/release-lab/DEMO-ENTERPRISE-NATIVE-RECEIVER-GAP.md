# Enterprise + Demo — signed receiver compatibility gap (20 Dec 2026)

## Verified source-level mismatch (not a CI verdict)

The combined transport pins an older signed Enterprise cold receiver through `full-enterprise-cold-oci.py`:

- `SOURCE = b812ad4b412b55571aadc262c4fdd3e6d490e252`
- `PRODUCER_RUN = 48168782921`

However `demo_native_evidence.py` explicitly admits **only** `SOURCE = 7001b19b20faf8d466a1f1eeb09244a623874723` and producer run `50532633100`, plus the dedicated GitHub-hosted LAB branch. Its `scope()` rejects any other tuple before ingestion.

The current `full-enterprise-combined-startup.py` imports `publish_campaign` unconditionally in the Demo callback and passes `SOURCE` and `producer_run`. Therefore the installed native Evidence campaign cannot pass against the historical `b812ad4` source: it fails at the source identity gate, independently of runner queue state. Do **not** loosen the source pin or remove the scope check just to make CI green.

A second compatibility risk exists: the same callback calls `GET /api/v1/enterprise-discovery` unconditionally, whereas the technical startup's own discovery qualification is gated to source revisions `19b752ae...` and `e4e006cf...`. Endpoint availability on the pinned signed receiver is **not yet proven**.

## Minimal corrective path

1. Establish one authenticated tuple for the signed Enterprise OCI payload: source SHA, producer run, receiver daemon, BOM, archive, and public-key fingerprint. Reuse an existing signed producer artifact; do not silently substitute an unverified source checkout.
2. Align the combined receiver's **actual imported OCI source** with the independently approved native campaign's source/producer tuple, or explicitly mark the native campaign `NOT_QUALIFIED_SOURCE_MISMATCH` and omit claims of native interop. Do not equate source checkout revision with the imported OCI source.
3. Prove `/api/v1/enterprise-discovery`, `/api/v1/ingest/create` and `/api/v1/incident-context/dynamic` on the **installed signed GAMMA** before enabling native campaign qualification. Record bounded, identity-bound request/response receipts; no synthetic fixture substituted for installed readback.
4. Only then run the Demo install/remove callback, checking unchanged Enterprise container IDs, start times, healthy state, Run counts, Evidence identity/hash and GAMMA availability. Report resource continuity and functional continuity separately.
5. Keep `production_authorized=false`; no automatic remediation or production claim. Reuse previously successful Demo package and source POC tests without requalifying them.

## Evidence status

- Historical Demo addon package/receiver/isolation workflow `50683394506`: 5/5 PASS; **not** signed Enterprise + Demo functional coexistence.
- Current combined receiver and controller workflows: pending/queued at the time of this audit; no native installed campaign PASS claim.
- This document is a source-level blocker report only, not a runtime proof.
