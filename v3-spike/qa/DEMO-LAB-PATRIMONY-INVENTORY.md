# Demo / LAB / Bench / Simulation — recovery inventory
Date: 2026-12-20. Baseline LAB branch lab/e17-current-pin-gate-20261220. Partial verified inventory; no additive unique scenario count or production qualification.

| Asset | Source | Status |
|---|---|---|
| Enterprise 32 scenarios | v3-spike/qa/scenario-matrix.csv | present, modeled |
| E10 generator 16 scenarios | v3-spike/vertical/enterprise_scenarios.py | present, metric baseline/fault + log/event |
| Datacenter 8 | 00d15f396455dca3f32a7425d8271977937364b0 | historical separate campaign |
| SAN/array/NAS | v3-spike/kit/san-sim/README.md | present, optional outside signed OCI; 3 SAN profiles, 24 block and 18 NAS combinations; mock API/observer/Evidence draft |
| Capacity LAB | v3-spike/kit/compose.capacity-lab.yml | present, bounded CPU/disk/SQL |
| NAS capacity Twin bench | v3-spike/qa/nas_capacity_twin_bench.py | present, archive replay into Core/Twin/Evidence |
| E21 dual-model | v3-spike/vertical/E21-REAL-MODEL.md | present, actual historical CPU inference |
| E22 RAG | v3-spike/vertical/E22-HISTORICAL-RAG.md | present, historical reference contract |
| E23 ledger | v3-spike/vertical/E23-AI-LEDGER.md | present, p50/p95 and reported usage |
| E17 target | v3-spike/kit/compose.e17-product-ci.yml | present, disposable CI |
| NovaShop | v3-spike/qa/novashop/CONVERGENCE-L4.md | present, mixed historical physical/contract evidence |
| Enterprise demo guide | 13e843fdff9b55214ab28583c68fc12844214042:v3-spike/DEMO-ENTREPRISE.md | historical, path absent in LAB |
| Demo Studio V2 | feat/demo-studio-v2-delivery-20261028 | branch found, full inventory pending |
| Unified GAMMA demo | 6971adaaaa26ee392aaf8d934201bc68efbfc2a8 | historical operator.html and storage/E34 browser bindings |
| Playability audit | 4fee528c2c51c46609459d9c577aa443360153cc | historical audit, distinct modeled/physical evidence |

Other repositories checked: AIOPS_GAMMA README describes initial modular FastAPI/Postgres project; aiops-recovery-data README describes historical backup assets (not inspected); observability-stack README describes upstream telemetry stack, not proven integrated; aiops-debian-rebuild-private README only title; aiops-qa-evidence README unavailable.

Next: enumerate complete trees and historical branches, reconcile scenario IDs and metric units, compare current files, attach exact receipts, recover existing Demo Studio UI and optional compose profiles before new implementation. No secrets or backup payloads inspected. No runtime changes.
