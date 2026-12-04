# Multiconsole source LAB — convergence candidate

This candidate combines exact previously qualified source lots on the Enterprise reference, without merging CENTRAL or changing the signed Enterprise BOM. No claim that isolated PASS transfers to this new tuple. The imported 25 blobs are identical; no overlapping edits or deleted files. Existing individual CI workflows retain their original branch filters.

## Launch topology

Reuse the guarded source-kit launcher in a dedicated rootless synthetic LAB. The base Compose file remains `v3-spike/kit/compose.poc-source.yml`. Compose overlays (relative paths resolved by base file) are `v3-spike/kit/observability/compose.yml` and `v3-spike/kit/n8n/compose.yml`. Profiles: orchestration, observability, n8n-lab. One project, one canonical Core/PG/Twin/Evidence/Policy/Worker/Temporal. No AIOPS2 services. Existing observability overlay keeps Grafana off backend; n8n sees only its private integration network; gateway joins integration and backend, receives distinct token, no published port. n8n remains CLI-only at this stage. Temporal UI write actions disabled; access via dynamic loopback. Prometheus/Grafana loopback only. No public endpoint, no host socket, no production authority.

The source launcher must initialize its env before rendering the combined Compose. Use verified image digests from original receipts and fresh private ephemeral credentials; do not copy credentials into version control. The combined profile must be qualified on a fresh isolated runner before any claim of runtime integration.

## Minimal new gate

Validate exact blob identity, render combined Compose without exposing real credentials, then in a disposable rootless LAB start one shared base and the optional consoles; verify network isolation and 5 scrape targets, three canonical n8n admissions and one repeat, one boundary-only Temporal workflow, readback in Grafana/Prometheus and PostgreSQL on the shared store. No six-episode replay, no new model training/inference, no rebuild of the qualified OCI reference. All previous receipts remain separate. This step is not yet executed.

## Temporal UI evidence

Run 47393474987 SUCCESS on 58137de5. Original ZIP 15871162407 SHA256 c58e969410dcd8d13b01560a4c7fcfa19842909a9531f1b80e5e228da5e6e3ec and checkpoint 15871927040 SHA256 7a2644a8096000ca34f7add8d8229de2eca0d2e329552b578ab06d3c34a82a00 verified by download, CRC, exact image digest and visual inspection. RUN-7528AB6BA34C67D6, 17 history events, 2 activities, Core BLOCKED, history and six SQL tables unchanged, one external GET blocked, zero local nonread attempts. PNG ce80255e4cca2a7bf4b30b472a46a0230b0bfb4547cdbd17b258cd9d9ae7c369. Temporal COMPLETED is not business recovery.

## GLPI — ITSM native V3 (reused, pending common qualification)

Existing files: glpi-native.compose.yml, glpi-native-fixture.php, glpi_rest.py, glpi_bridge.py, glpi_demo.py and existing tests. The native V3 target is GLPI 12.0.2 + MariaDB 10.11, unlike legacy AIOPS2 11.0.9/11.4. No assertion these are latest releases. Reuse the standalone GLPI Compose as a separate project on the same disposable rootless daemon; private DB network, only dynamic loopback UI, no product backend access. The bridge reads canonical Core, Twin and Evidence through existing loopback clients, binds the seeded synthetic ticket to RUN-CI-CONTEXT, produces a private Copilot preview with evidence hashes but never posts. The fixture uses the default admin only in an empty disposable GLPI DB; no least-privilege certification. New targeted workflow qualifies native REST authentication/session close, actual canonical context, preview and unchanged data; no AI model claim, no real ticket publication or remediation. The combined full multiconsole gate and UI screenshot remain pending. OCI Enterprise BOM unchanged.

## Mandatory functional screenshots

All six interfaces in [capture acceptance](capture-acceptance.json) are mandatory; no synthetic mockup or screenshot of a login page counts. GLPI native REST/Core PASS on e0674a73 (47395468610, archive 15871838725, SHA256 e316e2bfd6804e0c062efcb69606a1a038726eb11bc2a830927bf3673b9ff901, CRC verified; ticket 1, followup 1, 2 Evidence, no publication). Capture recipes add only browser qualification on disposable LABs. GLPI reuses existing fresh fixture; n8n uses temporary loopback UI, own isolated owner and one intentional repeat checked against gateway and SQL. Capture artifacts only published on complete success, business receipts preserved independently. Browser route/selector and owner setup must be validated by real CI. Separate LAB screenshots must be labelled, not presented as a synchronized common runtime.
