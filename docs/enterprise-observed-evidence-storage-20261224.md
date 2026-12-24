# Enterprise observed Evidence storage boundary (2026-12-24)

This Enterprise-owned change adds `app/evidence/observed_admission.py` and migration `014_observed_evidence_storage.sql`. The table stores immutable original packet bytes, SHA-256, canonical Core Run and tenant identities; unique keys reject concurrent duplicate external IDs and idempotency keys. The existing append-only trigger prevents UPDATE/DELETE. The migration deliberately grants no new API access.

**Unqualified:** No authenticated tenant principal, ownership ACL, transactional conflict/readback handler, RLS policy, migration application receipt, production authorization or GAMMA projection has been implemented or verified. The current generic `/api/evidence` endpoints must **not** be reused as a tenant-authenticated receiver.

**Next:** implement server-side authentication and Core Run tenant ownership, conflict-safe insert/replay with a single transaction, byte-for-byte independent readback scoped by authorized tenant/Run, negative cross-tenant and timeout tests; then connect optional Demo via its explicit adapter. Enterprise must remain independently installable.

Focused admission tests: https://github.com/alimtalbi-ata/aiops/actions/runs/51603434659 (SUCCESS on earlier source HEAD `515c42df`). SQL migration has **not** been executed or qualified.
