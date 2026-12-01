# Consolidated LAB qualification — 2026-12-01

## Exact source and evidence

- Source c5678dbb6232d1a4f0348abbc8ab8f5729ea3e19, [run 46542527955](https://github.com/alimtalbi-ata/aiops/actions/runs/46542527955), artifact 15438181588.
- ZIP SHA-256 `41caa56f10e631268a228e995a3b8ccfd69a8a941f569a13d198dcc38d162962`. CRC and 18 PNG decoding checked independently by PO Python tooling.
- `capacity-real-ai.json`, `capacity-real-ai-readback.json`, `capacity-semantic.json`, `capacity-learn-recurrence.json`, `capacity-learn-browser.json`.

| KPI | Result |
| --- | --- |
| Real model-led recovered / learned | 3 / 3 |
| Reversed order incidents safely escalated | 3 / 3 |
| Raw Critic correct positive / negative | 3 / 3 and 3 / 3 |
| Validated calls for six positive/negative reviews | 12 / 12 |
| New advisory occurrences with historical reference | 3 / 3 |
| Applicable historical reference evaluations | 6 / 6 |
| Both models applicable | 3 / 3 |
| Negative, uncertain, unreviewed | 0 / 0 / 0 |
| Historical recovery browser views | 6 |
| Browser views without local dispatch | 9 |
| Post-restart readback | PASS; no inference or workflow submission |
| Median Analyst / Critic latency, six-case audit | 2702.595 / 38607.9815 ms |

Recurrence run identities: CPU RUN-857AA7E60072C148; SQL RUN-033825C621E8C67C; disk RUN-4CAAFD857595D1A4. Advisory only; no action permission, no causal proof. Three scoped examples do not establish general model quality.

## Kit evidence (separate source)

- 2a73512999254e5805e265a5ab226395f7daa43b, run 46542980970 SUCCESS, artifact 15437064157, ZIP SHA-256 `b8b7dca8c4f080d9ec3c464019fa27446f7a20eed8b43d933a682559e562ba51`, CRC / 18 PNG checked, 3 recovered/learned and 3 safe negative.
- 9cca6656418585e3b2bbb4c0e2dbc458583dc865, run 46544277995 rootless job 142290760036, installed capacity preflight step SUCCESS, lifecycle backup and isolated restore steps SUCCESS; full workflow in progress at recording.
- These are distinct sources. No qualification is transferred to a new merged tree without rerun.
- HOLD L4. Client activation outside CI, unknown/simultaneous cases, product BOM, vulnerability/provenance and OCI capacity delivery remain open.
