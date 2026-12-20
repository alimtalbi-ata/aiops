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

## Physical NovaShop reuse and evidence boundary (2026-12-20)

Source inspection on this branch:
- `v3-spike/qa/novashop_redis_campaign.py` already contains an opt-in `--publish` path that obtains a fresh Redis dependency observation and calls `core_ingest.create_and_persist(fresh_records(...), core_port, token, evidence_port)`. Optional Twin, read-only preaction, model ledger, policy and native-authority gates are already present. **Do not implement a second Enterprise publisher in Demo.**
- `v3-spike/qa/novashop_s3_campaign.py` runs a disposable physical S3 outage, observes HTTP 503 media, checks order/catalog continuity, recovers storage and verifies SHA256 persistence; its `correlation()` invokes local `ingestion_demo.ingest` only. **This is not evidence of Enterprise Core/Evidence publication.**
- `demo_catalog.py --datacenter --tick 1` yields 8 modeled batches / 32 records. `demo_campaign_receipt.py` validates the signed package's source data, but its `enterprise_ingested=false` is intentional. Modeled Datacenter and physical NovaShop are separate evidence classes and must not be merged as one measured incident.

### Minimal next end-to-end gate
1. Run existing Redis `--publish` campaign only against disposable LAB services with independent Core/Evidence, fresh tenant-scoped observations and verified returned run ID; archive the existing physical receipt.
2. Read back that exact run and its Evidence through the supported Enterprise API; assert matching run, tenant, timestamps, observation and incident identity. Do not equate local correlation with persisted Enterprise ingestion.
3. Display that same run in GAMMA and capture read-only desktop evidence with source SHA, run ID and screenshot hashes.
4. For S3, reuse the existing physical receipt first. Only qualify Enterprise ingestion when a source-supported publication path exists; never synthesize an Enterprise success receipt.
5. Keep OCI Enterprise installable and operational with Demo absent. Demo removal must preserve Enterprise containers, volumes, networks and run history.

Current status: **source capability inspected; physical-to-Enterprise-to-GAMMA runtime proof NOT QUALIFIED**. No production authorization follows from this inventory.


## Qualification physique observée — 20 décembre 2026

- [GitHub Actions 50675853343](https://github.com/alimtalbi-ata/aiops/actions/runs/50675853343) : jobs `novashop-isolated`, `package` et `storage-gamma-contract` SUCCESS. Le job `receiver` reste en attente au dernier relevé. Ces résultats concernent le SHA de cette campagne, pas automatiquement les commits ultérieurs.
- [Producteur Enterprise 50675047785](https://github.com/alimtalbi-ata/aiops/actions/runs/50675047785) : `producer` SUCCESS, 24 images et preuves signées conservées ; installation réceptrice Enterprise non qualifiée par ce seul succès.
- Le reçu `physical-index.json` conserve les empreintes des reçus Redis et S3, exige panne puis récupération observées et, pour S3, trois HTTP 503 pendant la panne puis trois HTTP 200 avant/après, avec persistance SHA256. Le succès du job physique d'une révision antérieure ne qualifie pas automatiquement ces exigences nouvelles.
- Aucune preuve de lecture indépendante Core/Evidence/GAMMA n'est encore attachée à ces deux campagnes. Ne pas convertir `redis_publication_reported` en `enterprise_readback_qualified` : la publication déclarée n'est pas une lecture API indépendante.
- Suite : terminer la réception OCI Demo, réutiliser le `--publish` existant de `novashop_redis_campaign.py` sur Enterprise LAB installé, puis conserver les réponses Core/Evidence et la vue GAMMA du même `run_id`. Ne pas ajouter de dépendance Demo au producteur Enterprise.
