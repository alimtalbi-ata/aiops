# Full Enterprise — installed intake qualification, 2026-12-08

Classification: **V3_FULL_ENTERPRISE_INSTALLED_INTAKE_JOIN_AUDIT_ONLY**. Isolated LAB, no production authorization.

## Provenance and independent archive review

- Producer [48122914856](https://github.com/alimtalbi-ata/aiops/actions/runs/48122914856), source `45ea8d4739f650340368b5499e2ace7bb49a69b6`.
- Receiver [48148974807](https://github.com/alimtalbi-ata/aiops/actions/runs/48148974807), checkout [89c79e59](https://github.com/alimtalbi-ata/aiops/commit/89c79e594cf5f4882fc4895bddcc3a30defa9ac1), job 147770591066, 11/11 steps SUCCESS.
- Original [16210816494](https://github.com/alimtalbi-ata/aiops/actions/runs/48148974807/artifacts/16210816494), 17,794 bytes, SHA-256 `c2c8ea33bcb4eda4586494ce851f9d3f9c3278ae62c2f5194e4a8d4a0d9547a8` recalculated independently, 16 members, ZIP CRC OK.
- Producer daemon `c9de2687-a29f-414f-92c6-dce93faedee6`, distinct receiver `ce32fbce-dcc2-4a93-9e7a-201b8611753b`.
- BOM `sha256:65950d8b184f9927bc83e1c542f25fd5a1aa34dba7b4c7e8b709bfebc6895693`; OCI archive `sha256:bc95b3301e05ec042c567c377c267c4e49e425babd32f75d4d5b93b9239e347d`.
- Original support ZIP 16195219837, 8,878,193 bytes, 1s; OCI ZIP 16196399849, 3,513,569,416 bytes, 127s. Both first-attempt success. No product rebuild.

## Cross-receipt checks on original ZIP

| Check | Result | Source members |
|---|---|---|
| Signed restore, support, SBOM, 24 images, 236 blobs | PASS | receipt.json, signature.json, sbom.json, restore.json, unpack.json |
| 13 technical + 6 business, 19 distinct container IDs, each image ID equals its sealed restored role | PASS | containers.json, business-startup.json, cold-images.json |
| Same source, daemon and BOM in all six technical/business/intake/ticket/observability/combined receipts | PASS | corresponding receipts |
| Archive identity in intake, ticket, observability and combined receipts | PASS | corresponding receipts |
| Actual intake receipt SHA-256 equals references in both GLPI and observability receipts | PASS | n8n-installed-intake.json, glpi-installed-ticket.json, n8n-installed-observability.json |
| Canonical Run and incident equal gateway, GLPI and observability identities | PASS | same three receipts |
| Exactly one intake execution, CREATED, zero execution receipts, gates and nonpending stages | PASS | n8n-installed-intake.json |
| Ticket 1 created and read back by native REST, status 1 | PASS (reported native receipt) | glpi-installed-ticket.json |
| All four SQL gauges match both Prometheus and Grafana; total +1, others unchanged | PASS, 8 comparisons | n8n-installed-observability.json |
| 12 dashboard panels, 18 queries | PASS (signed dashboard readback) | dashboard.json |

Run `RUN-DC3E3A79F9105854`, incident `INC-N8N-LAB-VCENTER_API_DOWN-INSTALLED1`, family VCENTER_API_DOWN, tenant synthetic-demo, mode DEMO, scenario N8N-SYNTHETIC-INTAKE. n8n workflow V3N8NWORKFLOW001.

Intake receipt file SHA-256 `sha256:b98eb3a94c11bb27050189209d3958a5113d88aec5661de9c4a5cdce810faf55` reproduced over original bytes. GLPI receipt native ticket hash `7bc0149b8617b01a7ea4752751d5319f3811a53c4e496caf1778d9d89518cf28` is reported, not independently recomputed because raw REST payload is not included.

| Metric | SQL before | SQL after | Prometheus | Grafana |
|---|---:|---:|---:|---:|
| aiops_runs_total | 1 | 2 | 2 | 2 |
| aiops_runs_running | 0 | 0 | 0 | 0 |
| aiops_runs_blocked | 0 | 0 | 0 | 0 |
| aiops_runs_resolved | 0 | 0 | 0 | 0 |

## Scope and next integration

Native installed intake and GLPI projection qualified, aggregate observability qualified. No individual fault measurement, RCA, Analyst/Critic inference, Temporal business workflow, Worker action, physical Verify, Learn, recovery, native capture or Mattermost callback in this run. Root cause UNKNOWN; action_authorized=false, production_authorized=false, runtime_qualified=false, cold_install_qualified=false. Do not equate signed installation and service startup with complete product readiness. This ZIP was verified against its reported digest and cross-receipt relationships, not a new independent runtime execution or signature re-verification of the 3.51 GB archive.

Capture contracts [GLPI 48149583609](https://github.com/alimtalbi-ata/aiops/actions/runs/48149583609) and [Grafana 48150305517](https://github.com/alimtalbi-ata/aiops/actions/runs/48150305517) SUCCESS on separate prep branch; no PNG produced. Do not replay an intake solely to reconfirm this result. A/C should combine native captures with the next necessary installed business campaign; preserve original identifiers and classify a new runtime separately. B/C must connect the canonical incident to the existing measured scenario/Policy/Temporal/Worker/Verify mechanisms, without inventing causal links between VCENTER_API_DOWN and the previously qualified E32 cache incident. D should independently review original ZIP and this scope; CENTRAL retains merge hold until appropriate convergence and independent review.
