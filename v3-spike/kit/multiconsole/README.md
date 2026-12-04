# Multiconsole source LAB — convergence candidate

This candidate combines exact previously qualified source lots on the Enterprise reference, without merging CENTRAL or changing the signed Enterprise BOM. No claim that isolated PASS transfers to this new tuple. The imported 25 blobs are identical; no overlapping edits or deleted files. Existing individual CI workflows retain their original branch filters.

## Launch topology

Reuse the guarded source-kit launcher in a dedicated rootless synthetic LAB. The base Compose file remains `v3-spike/kit/compose.poc-source.yml`. Compose overlays (relative paths resolved by base file) are `v3-spike/kit/observability/compose.yml` and `v3-spike/kit/n8n/compose.yml`. Profiles: orchestration, observability, n8n-lab. One project, one canonical Core/PG/Twin/Evidence/Policy/Worker/Temporal. No AIOPS2 services. Existing observability overlay keeps Grafana off backend; n8n sees only its private integration network; gateway joins integration and backend, receives distinct token, no published port. n8n remains CLI-only at this stage. Temporal UI write actions disabled; access via dynamic loopback. Prometheus/Grafana loopback only. No public endpoint, no host socket, no production authority.

The source launcher must initialize its env before rendering the combined Compose. Use verified image digests from original receipts and fresh private ephemeral credentials; do not copy credentials into version control. The combined profile must be qualified on a fresh isolated runner before any claim of runtime integration.

## Minimal new gate

Validate exact blob identity, render combined Compose without exposing real credentials, then in a disposable rootless LAB start one shared base and the optional consoles; verify network isolation and 5 scrape targets, three canonical n8n admissions and one repeat, one boundary-only Temporal workflow, readback in Grafana/Prometheus and PostgreSQL on the shared store. No six-episode replay, no new model training/inference, no rebuild of the qualified OCI reference. All previous receipts remain separate. This step is not yet executed.

## Temporal UI evidence

Run 47393474987 SUCCESS on 58137de5. Original ZIP 15871162407 SHA256 c58e969410dcd8d13b01560a4c7fcfa19842909a9531f1b80e5e228da5e6e3ec and checkpoint 15871927040 SHA256 7a2644a8096000ca34f7add8d8229de2eca0d2e329552b578ab06d3c34a82a00 verified by download, CRC, exact image digest and visual inspection. RUN-7528AB6BA34C67D6, 17 history events, 2 activities, Core BLOCKED, history and six SQL tables unchanged, one external GET blocked, zero local nonread attempts. PNG ce80255e4cca2a7bf4b30b472a46a0230b0bfb4547cdbd17b258cd9d9ae7c369. Temporal COMPLETED is not business recovery.
