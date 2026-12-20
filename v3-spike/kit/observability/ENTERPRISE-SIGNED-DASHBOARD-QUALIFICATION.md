# Grafana Command Center — signed Enterprise qualification boundary

This document describes the existing verification path. It does **not** certify a new signed Enterprise distribution.

## Two distinct input modes

- **Source / unsealed:** `named_e17_observability.render(..., sealed_assets=None)` reads the Grafana dashboard, datasource and provider from `v3-spike/kit/observability/`.
- **Signed / sealed:** `named_e17_observability.signed_assets(bundle, support_sha)` reads `console-distribution-manifest.json` from the receiver bundle, checks the manifest SHA against the signature statement, then verifies each asset SHA against `manifest["files"]`. `render(..., sealed_assets=...)` uses those **bundle bytes**, not the checkout's source dashboard.
- The E17 runtime obtains `support_sha` from `signature.json` under `statement["support_manifest_sha256"]`.

A source dashboard edit cannot retroactively update an already signed bundle. Do not edit historical signed artifacts or weaken `signed_assets`.

## Current change

PR #1134 preserves dashboard UID `aiops-v3-lab`, datasource UID `v3-lab-prometheus`, the original 12 panels and adds four panels based on native Prometheus scrape metrics. Scrape success is not service availability. Scrape duration is not E17 end-user latency.

## Minimal acceptance evidence before merging or claiming signed distribution

1. Produce a **new** Enterprise bundle using the existing authorized packaging/signing workflow at the intended source SHA. Record the source SHA, support manifest SHA, and signature statement.
2. Confirm `observability/grafana-dashboard.json` in the new bundle contains the intended dashboard UID and 16 distinct panel IDs, and that its bytes hash to `sha256:` plus `console-distribution-manifest.json["files"]["observability/grafana-dashboard.json"]`. Confirm the support manifest SHA matches the signed statement.
3. Run the existing named E17 sealed-asset admission path against that bundle; retain the verification receipt and refuse any mismatch. Do not re-sign or rewrite the old distribution.
4. Verify the running Grafana actually provisions that dashboard and datasource, with the five existing Prometheus jobs. Record a screenshot/readback tied to the exact source SHA and run. Distinguish missing targets, failed scrapes, and observed application health.
5. Keep PR draft until these signed-bundle and rendering proofs exist. Source-kit Quality Gates / Rootless success alone does not satisfy steps 1–4.

## Located Enterprise manifest producer

- `v3-spike/kit/release-lab/full-enterprise-support.py` is the full Enterprise support-manifest producer. Its `main()` first verifies the technical-console manifest against `assemble-console-addon.files(bundle)`, adds the business profiles, switches classification to `V3_FULL_ENTERPRISE_BUNDLE_CONTENT`, and rebuilds `manifest["files"]` from `addon.files(bundle)` before writing `console-distribution-manifest.json`. The source Grafana dashboard must therefore be staged into the console bundle **before** this closure; editing it afterwards invalidates the signed support digest.
- `v3-spike/kit/release-lab/distribution_manifest.py` constructs the Ed25519 statement with `support_manifest_sha256`; the signed statement authenticates the support manifest, not just the OCI images. The trusted public key must still be independently pinned.
- Producer discovery is complete. Remaining evidence is a newly produced bundle with the intended dashboard bytes, its signed statement, receiver verification and Grafana readback.

## Existing implementation references

- `v3-spike/kit/release-lab/named_e17_observability.py`: `signed_assets` (manifest/asset SHA checks), `render` (source versus sealed selection), Grafana read-only mounts.
- `v3-spike/kit/release-lab/named_e17_runtime_ci.py`: signature statement and `support_manifest_sha256` handoff.
- `v3-spike/kit/release-lab/assemble.py`: produces a **different** `V3_DISPOSABLE_LAB_KIT` `manifest.json`; this is not the Enterprise support manifest generator.

**Status:** Enterprise manifest producer identified; source CI qualified at commit `3fe66a993f4dd8e4f8b9f1dd045d4f3be9c43dd9`; signed Enterprise packaging and Grafana runtime rendering not yet qualified.
