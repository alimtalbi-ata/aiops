# Optional V3 LAB observability configuration — candidate only

Derived from existing AIOPS2 Prometheus/Grafana configs. This is not a deployable profile yet; no new public ports, credentials, Docker socket or Compose changes. Attach only to the same disposable V3 backend after image digests, network isolation and access controls are reviewed. Do not mix with AIOPS2.

Five scrape targets: core:810, twin:811, evidence:812, policy:813, worker:815. Core and Twin return existing counts with Prometheus text media type; Evidence adds aggregate count from canonical DB; Policy returns service presence, not a decision; V3 Worker reuses existing read-only readiness and returns 503 when unavailable. Counts are global LAB gauges (including legacy *_total names), not per-tenant data or monotonic counters. No inferred incident recovery, SLA, MTTD, MTTR or latency metrics. Dashboard shows scrape status, not proof of recovery. No fallback to zero on missing series.

Next gate: inspect exact HTTP content type and body, parse via Prometheus on disposable backend; compare counts with canonical read-only SQL, verify worker readiness failure, bind datasource and render dashboard. No business campaign replay needed. Keep this branch separate from qualified c1e4a4f4 and CENTRAL until D/C approve. Production DENY. Runtime qualification not claimed.
