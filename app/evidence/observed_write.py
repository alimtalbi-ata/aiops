"""Enterprise observed Evidence write-once repository.

Requires a trusted, authenticated principal supplied by server middleware and
an authoritative server-provisioned Core Run ownership mapping. No HTTP route.
"""
from observed_admission import validate_observed_source
from observed_scope import authorize_observed_scope, AdmissionDenied


class ObservedWriteConflict(ValueError):
    pass


def write_observed_once(*, conn, principal, tenant_id, run_id, external_id,
                        source_base64, source_sha256, idempotency_key, evidence_id):
    if conn is None:
        raise AdmissionDenied("database unavailable")
    if not isinstance(evidence_id, str) or not evidence_id or len(evidence_id) > 256:
        raise ValueError("invalid evidence id")
    checked = validate_observed_source(
        tenant_id=tenant_id, run_id=run_id, external_id=external_id,
        source_base64=source_base64, source_sha256=source_sha256,
        idempotency_key=idempotency_key,
    )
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
            "insert into aiops.observed_evidence "
            "(evidence_id,tenant_id,run_id,external_id,idempotency_key,source_sha256,source_bytes) "
            "values (%s,%s,%s,%s,%s,%s,%s) "
            "on conflict (tenant_id,run_id,idempotency_key) do nothing "
            "returning evidence_id,external_id,source_sha256,source_bytes",
            (evidence_id, tenant_id, run_id, external_id, idempotency_key,
             source_sha256, checked["source_bytes"]),
        )
        row = cur.fetchone()
        if row is not None:
            return {"evidence_id": row[0], "inserted": True}
        cur.execute(
            "select evidence_id,external_id,source_sha256,source_bytes "
            "from aiops.observed_evidence "
            "where tenant_id=%s and run_id=%s and idempotency_key=%s",
            (tenant_id, run_id, idempotency_key),
        )
        existing = cur.fetchone()
    if (existing is None or existing[1] != external_id or
            existing[2] != source_sha256 or bytes(existing[3]) != checked["source_bytes"]):
        raise ObservedWriteConflict("idempotency key conflict or unavailable readback")
    return {"evidence_id": existing[0], "inserted": False}
