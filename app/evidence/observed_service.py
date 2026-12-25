"""Enterprise observed Evidence service boundary, independent of HTTP and Demo.

Only the Enterprise server may supply the signing secret and database connection.
Callers must commit successful writes before acknowledging delivery.
"""
from observed_service_identity import verify_service_token
from observed_write import write_observed_once
from observed_readback import read_observed_for_principal


def admit_observed(*, token, server_secret, conn, tenant_id, run_id,
                   external_id, source_base64, source_sha256, idempotency_key,
                   evidence_id, now=None):
    principal = verify_service_token(token=token, secret=server_secret, now=now)
    return write_observed_once(
        conn=conn, principal=principal, tenant_id=tenant_id, run_id=run_id,
        external_id=external_id, source_base64=source_base64,
        source_sha256=source_sha256, idempotency_key=idempotency_key,
        evidence_id=evidence_id)


def read_observed(*, token, server_secret, conn, tenant_id, run_id,
                  external_id, now=None):
    principal = verify_service_token(token=token, secret=server_secret, now=now)
    return read_observed_for_principal(
        conn=conn, principal=principal, tenant_id=tenant_id, run_id=run_id,
        external_id=external_id)
