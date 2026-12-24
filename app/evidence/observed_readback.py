"""Read-only Enterprise observed Evidence access behind trusted server identity.

No HTTP route, credential parsing, or client-supplied authorization is provided.
The caller must supply a verified server principal and a trusted DB connection.
"""
import hashlib
from observed_scope import authorize_observed_scope, AdmissionDenied


def read_observed_for_principal(*, conn, principal, tenant_id, run_id, external_id):
    if not isinstance(external_id, str) or not external_id or len(external_id) > 256:
        raise ValueError("invalid observed Evidence external ID")
    if conn is None:
        raise AdmissionDenied("database unavailable")

    def owner_lookup(core_run_id):
        with conn.cursor() as cur:
            cur.execute(
                "select tenant_id from aiops.observed_run_owners where run_id = %s",
                (core_run_id,),
            )
            row = cur.fetchone()
            return row[0] if row is not None else None

    authorize_observed_scope(
        principal=principal, tenant_id=tenant_id, run_id=run_id,
        run_owner_lookup=owner_lookup,
    )
    with conn.cursor() as cur:
        cur.execute(
            "select source_bytes, source_sha256, evidence_id "
            "from aiops.observed_evidence "
            "where tenant_id = %s and run_id = %s and external_id = %s",
            (tenant_id, run_id, external_id),
        )
        row = cur.fetchone()
    if row is None:
        return None
    original = bytes(row[0])
    if hashlib.sha256(original).hexdigest() != row[1]:
        raise ValueError("stored observed Evidence digest mismatch")
    return {"source_bytes": original, "source_sha256": row[1],
            "evidence_id": row[2], "tenant_id": tenant_id, "run_id": run_id,
            "external_id": external_id}
