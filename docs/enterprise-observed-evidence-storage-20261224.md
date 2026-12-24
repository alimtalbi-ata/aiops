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
