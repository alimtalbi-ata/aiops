# Enterprise observed Evidence storage — qualification record (2026-12-24)

Enterprise-owned branch `feat/enterprise-observed-evidence-contract-20261224`, draft PR [#1168](https://github.com/alimtalbi-ata/aiops/pull/1168). Optional Demo remains a separate extension; it is **not** a dependency of Enterprise.

## Implemented and verified

- `app/evidence/observed_admission.py`: canonical tenant/Core Run, bounded original bytes (64 KiB), exact SHA-256, idempotency key.
- `app/evidence/observed_scope.py`: checks trusted-principal shape and tenant against server-provisioned Core Run ownership. **A caller-provided `verified=True` is not authentication**; only verified server middleware may construct the principal.
- `db/migrations/014_observed_evidence_storage.sql`: append-only observed Evidence, original `bytea`, SHA-256 constraint, composite tenant/Run ownership FK, unique external ID and idempotency keys, explicit PUBLIC privilege revocation.
- `app/evidence/observed_write.py`: parameterized one-shot INSERT and exact-source replay comparison, no automatic retry after uncertain outcome. A database exception propagates; caller must reconcile by separately authorized readback. The caller owns the database transaction and must not report success until commit is confirmed.
- `app/evidence/observed_readback.py`: tenant/Run-scoped parameterized read and independent SHA-256 recheck.

### GitHub evidence (qualified on the stated historical heads, not a blanket qualification of latest PR head)

- [PostgreSQL integrity, ownership and immutability #51608716639](https://github.com/alimtalbi-ata/aiops/actions/runs/51608716639): SUCCESS at `c659bee9`.
- [PostgreSQL negative constraints #51610050549](https://github.com/alimtalbi-ata/aiops/actions/runs/51610050549): SUCCESS at `b1a956ff`.
- [Admission/readback digest #51610189022](https://github.com/alimtalbi-ata/aiops/actions/runs/51610189022): SUCCESS at `7e2c4385`.
- [Admission/write authorization #51609492457](https://github.com/alimtalbi-ata/aiops/actions/runs/51609492457): SUCCESS at `66c237d5`.

## Explicitly not qualified

- No actual server authentication or tenant identity middleware for the observed endpoint; do not use unprotected generic `/api/evidence`.
- No least-privilege deployed application role; current Compose PostgreSQL connection may have owner privileges. Revoking PUBLIC does not restrict table owners.
- The trusted Core Run ownership provisioning path is not installed; `observed_run_owners` is a server-owned mapping contract, not evidence that authentication is active.
- No installed Enterprise API route, deployed database migration receipt, end-to-end committed write/readback or GAMMA projection.
- The repository write function is not itself a transaction manager. A timeout after possible commit remains **UNKNOWN**, not a success or a reason for automatic retry.
- The PR remains DRAFT until authenticated, transactional Enterprise admission and readback are proven. No claim of production-ready observed Evidence is authorized by the current CI.

## Next implementation

Implement trusted server authentication, provision the tenant/Core Run ownership mapping via an authorized service, deploy least-privilege DB credentials, and test the single committed transaction plus independent readback. Then connect Demo's optional adapter without rebuilding or modifying Enterprise. Retain the three original ONTAP packets separately from the four model-generated alerts.


## Authenticated optional HTTP integration — 24 December 2026

- Enterprise-only `app/evidence/observed_http.py` defines an **unmounted** FastAPI router. It fails closed unless `AIOPS_OBSERVED_HTTP_ENABLED=1`, a server-held HMAC secret (minimum 32 bytes) and an authorized Bearer service token are present. No Demo dependency is introduced.
- The service token's signature, dedicated audience, tenant identity and five-minute maximum future expiration are verified before the DB connection. The server verifies Core Run ownership independently. A client-supplied tenant ID is never sufficient authorization.
- `observed_transaction.py` returns success only after the psycopg connection context exits successfully (commit); uncertain outcomes are not retried. Independent GET returns original bytes as Base64, with a SHA-256 integrity check.
- The focused HTTP tests and ephemeral PostgreSQL integration are CI-qualified at `1649559b`: [PostgreSQL run #51613615433](https://github.com/alimtalbi-ata/aiops/actions/runs/51613615433). Additional negative checks for foreign-tenant GET and malformed Bearer are newly added and require their own exact-head CI.
- Optional non-login DB roles are defined in `db/migrations/014_observed_evidence_roles_optional.sql`; they are not provisioned to real service identities. The ephemeral PostgreSQL HTTP test currently uses the CI owner credential, **not** a least-privilege service login.
- **Not qualified for deployment:** secret lifecycle and rotation; restricted login grants and credential isolation; real authenticated HTTP route mounting in `app/evidence/main.py`; installed OCI migration and real end-to-end admission; GAMMA projection. Do not equate synthetic CI coverage with deployed Enterprise acceptance.

### Restricted-login CI qualification (new, pending)

The PostgreSQL workflow now creates a disposable `observed_http_writer` LOGIN with only membership in the optional `aiops_observed_writer` NOLOGIN role. The signed HTTP write/read/replay/foreign-tenant suite uses this login instead of the PostgreSQL owner. Credentials are ephemeral, literal CI fixtures only, **not deployment secrets**. This exact-head change requires CI success before the restricted-login qualification can be claimed. Enterprise runtime still uses its existing database configuration and no route is mounted.


## Exact-head optional service mounting qualification — 25 December 2026

- Commit `0efa474d159a4c7cab6e9899de29f3267425974d` passed [focused Evidence admission #51805046017](https://github.com/alimtalbi-ata/aiops/actions/runs/51805046017) and [quality gates #51805053784](https://github.com/alimtalbi-ata/aiops/actions/runs/51805053784). The focused suite now executes HTTP authentication, transport, separate database credential denial, and real FastAPI app optional-mount tests; it checks actual OpenAPI paths in both enabled and disabled modes. Earlier failed runs are superseded by this exact-head success.
- `app/evidence/main.py` mounts the Enterprise-owned observed router **only** when `AIOPS_OBSERVED_HTTP_ENABLED=1`; the default service has no observed HTTP routes. `app/evidence/Dockerfile` provides the module import path. This is branch code, **not an installed Enterprise rollout**.
- `observed_db.py` uses separate `AIOPS_OBSERVED_WRITER_DATABASE_URL` and `AIOPS_OBSERVED_READER_DATABASE_URL`, with no fallback to owner-level `DATABASE_URL`. Ephemeral PostgreSQL role separation and signed HTTP read/write were previously qualified in [#51614507295](https://github.com/alimtalbi-ata/aiops/actions/runs/51614507295). Credentials, optional roles and migration are **not provisioned on the deployed OCI Enterprise**.
- Next acceptance: build and run the actual Evidence OCI image with the optional feature disabled/enabled in isolated deployment; apply migration and restricted roles using managed credentials, verify signed write + committed original bytes + independent readback + negative tenant/Run tests. Then integrate the optional Demo client and GAMMA projection. Do not merge this draft solely on focused CI evidence.


### Built OCI image smoke receipt — 25 December 2026

- Exact head `5abec10b4b5760780515dfe489de0122d4e2b559`: [actual Evidence Docker image smoke #51808824864 — SUCCESS](https://github.com/alimtalbi-ata/aiops/actions/runs/51808824864), [quality gates #51808833011 — SUCCESS](https://github.com/alimtalbi-ata/aiops/actions/runs/51808833011).
- The new `.github/workflows/v3-enterprise-observed-oci-smoke.yml` builds `app/evidence/Dockerfile` using the real `app/` context, starts Python inside the built image with network disabled and checks OpenAPI paths both with the observed feature OFF (default) and ON (explicit opt-in), including existing `/health`. No production credentials are used.
- Scope is strictly **OCI build/import and route registration**. It is not a running HTTP/DB end-to-end test. The separate ephemeral PostgreSQL signed HTTP integration with distinct writer and reader roles was previously successful [#51614507295](https://github.com/alimtalbi-ata/aiops/actions/runs/51614507295). Combining these in a single installed OCI + restricted PostgreSQL deployment, provisioning credentials and validating Demo/GAMMA remains pending. Do not rerun already qualified unit and PostgreSQL jobs without a relevant code change.


### Integrated real OCI + signed HTTP + restricted PostgreSQL — 25 December 2026

- Exact head `da80b1cf6be735bb78bb03777a95f7f9d2e61ad3`: [Enterprise observed Evidence OCI signed HTTP integration #51811094952 — SUCCESS](https://github.com/alimtalbi-ata/aiops/actions/runs/51811094952). The independent quality workflow [#51811103173](https://github.com/alimtalbi-ata/aiops/actions/runs/51811103173) was still queued at documentation time; do not imply its result.
- GitHub Actions built the actual `app/evidence/Dockerfile`, ran the Evidence HTTP process in a container, applied migrations 001/002/014 to disposable PostgreSQL 16, provisioned separate restricted writer and reader logins, and exercised signed HTTP admission, committed write, independent GET of original source bytes, identical replay, conflicting replay and foreign-tenant denial.
- **Qualification boundary:** This is isolated CI with fixture credentials and a synthetic single packet; it does not establish installed OCI Enterprise readiness, managed credential/secret rotation, all three ONTAP phases, a Demo-to-Enterprise network/authenticated adapter, GAMMA projection or production acceptance. The Enterprise image remains independent of Demo and the existing deployment is unchanged.


### Three-phase OCI HTTP readback — 25 December 2026

- Exact head `393160eba0e6f1d338b19005ad7b94e107d56c32`: [OCI signed HTTP + restricted PostgreSQL run #51811948705 — SUCCESS](https://github.com/alimtalbi-ata/aiops/actions/runs/51811948705). [Quality gates #51811956379](https://github.com/alimtalbi-ata/aiops/actions/runs/51811956379) were still running at this documentation point.
- The real Evidence OCI image accepts and independently reads three distinct synthetic phase fixtures (BASELINE, DEGRADED, RESTORED) with original-byte and SHA-256 comparison, in addition to the preexisting authenticated HTTP write/read/replay/conflict/foreign-tenant suite. Fixture external IDs were made disjoint from the initial degraded test to satisfy immutable uniqueness constraints; failed earlier run [#51811700504](https://github.com/alimtalbi-ata/aiops/actions/runs/51811700504) is superseded by this exact-head pass.
- **Not yet proven:** publication of the actual three original ONTAP simulator packets, authenticated optional Demo client adapter, installed Enterprise secret management and migration, GAMMA projection. Do not equate synthetic phase labels with source-play qualification.
