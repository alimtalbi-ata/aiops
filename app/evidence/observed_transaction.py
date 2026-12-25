"""Transaction-owning Enterprise observed Evidence adapter.

Connection factory must return a psycopg-style context manager that commits
on normal exit and rolls back on exception. Never retry an uncertain commit.
No HTTP route, client-provided database URL, or secret is accepted here.
"""
from observed_service import admit_observed, read_observed


def commit_observed_once(*, connection_factory, token, server_secret,
                         tenant_id, run_id, external_id, source_base64,
                         source_sha256, idempotency_key, evidence_id, now=None):
    if not callable(connection_factory):
        raise ValueError("server connection factory required")
    with connection_factory() as conn:
        result = admit_observed(
            token=token, server_secret=server_secret, conn=conn,
            tenant_id=tenant_id, run_id=run_id, external_id=external_id,
            source_base64=source_base64, source_sha256=source_sha256,
            idempotency_key=idempotency_key, evidence_id=evidence_id, now=now)
    # The result is not returned if transaction exit/commit raised.
    return result


def read_observed_independently(*, connection_factory, token, server_secret,
                                tenant_id, run_id, external_id, now=None):
    if not callable(connection_factory):
        raise ValueError("server connection factory required")
    with connection_factory() as conn:
        return read_observed(
            token=token, server_secret=server_secret, conn=conn,
            tenant_id=tenant_id, run_id=run_id, external_id=external_id,
            now=now)
