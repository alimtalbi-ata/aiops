# Demo datacenter recovery inventory

Status: source inspected, integration and current runtime qualification pending. Enterprise remains autonomous.

## Pinned sources
- `00d15f396455dca3f32a7425d8271977937364b0`: `v3-spike/vertical/enterprise_datacenter_scenarios.py`, `v3-spike/kit/poc-datacenter-gamma-browser.py`, `v3-spike/vertical/operator.html`.
- `5fadd16270974bf71755133e24b13d157cc2a429`: historical E17 runtime payload and history reader, CI and reader tests (commit file list inspected).
- `ef036075fb1d1c9df171f060c614ae854792b9b2`: historical datacenter order test and CI (commit file list inspected).

## Canonical modeled catalog
| ID | Baseline | Incident | Unit |
|---|---:|---:|---|
| ESXI_HOST_DOWN | 1 | 0 | binary |
| NOVA_COMPUTE_DOWN | 1 | 0 | binary |
| NEUTRON_NETWORK_FAILURE | 0 | 100 | percent |
| SAN_MULTIPATH_DEGRADED | 4 | 1 | count |
| NAS_QUOTA_EXHAUSTION | 1073741824 | 0 | bytes |
| LB_SATURATION | 120 | 10000 | count |
| FIREWALL_SESSION_FULL | 25 | 100 | percent |
| OBJECT_CAPACITY | 10737418240 | 0 | bytes |

Catalog version ENTERPRISE_DATACENTER_V3. Reuses enterprise_catalog_v2 generator and validation. MODEL_GENERATED, DOCUMENTED_ONLY, RELATED_NOT_EQUIVALENT, measurement_performed=false, action_authorized=false, production_authorized=false. Preserve identifiers, units, provenance and Paris/Lyon topology. Do not copy Enterprise internals into Demo; expose via versioned integration contract.

Historical browser test expects eight distinct persisted runs, 32 distinct Evidence items, zero Worker executions, read-only Chromium 1600x1000, and explicit modeled/not measured labels. These are test expectations, not a new PASS.

## Next gates
1. Compare pinned sources with current branch and inventory existing runtime/OCI assets before porting.
2. Reuse catalog IDs and map existing storage profiles without inventing equivalent incident IDs.
3. Add optional Demo packaging and GAMMA discovery via versioned API; no Enterprise DB/socket access.
4. Extend inventory to physical servers, power/cooling, DNS/LDAP/AD, Proxmox, Oracle RAC and other requested domains. Distinguish logical models, protocol emulation and measured runtime; no proprietary image redistribution without rights.
5. Independently qualify on disposable CI, including negative compatibility and removal tests. No production authorization.
