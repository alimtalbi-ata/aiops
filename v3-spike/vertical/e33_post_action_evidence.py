"""Private LAB adapter: publish only a previously persisted measurement.

Invoke after independent Temporal/Policy/Worker/Core reconciliation. Never
publish a request-provided proof or infer canonical closure or Learn authority.
"""
from bounded_http_transport import get_ingestion_evidence, post_legacy_evidence_json
from evidence_retrieval import index_references, validated_reference
from lab_enterprise_component_proxies import digest, require
from core.v3_e33_verify_receipt import read_lab_verify_receipt

SOURCE = "v3-e33-post-action-measurement"


def publish_measurement(conn, run_id, *, evidence_port, enabled=False):
    require(enabled is True, "private LAB publication disabled")
    receipt = read_lab_verify_receipt(conn, run_id)
    require(receipt is not None, "persisted measurement required")
    proof = receipt["proof"]
    require(proof["classification"] == "V3_E33_DISPOSABLE_VERIFY_INPUT_ONLY"
            and proof["core_status"] == "CREATED" and proof["core_version"] == 1
            and proof["production_authorized"] is False
            and proof["post_action_evidence_published"] is False,
            "unqualified LAB measurement")
    original = index_references(proof["original_evidence"])
    require(len(original) == 4, "original corpus required")
    payload = {k: proof[k] for k in (
        "run_id", "incident_id", "target_id", "temporal_run_id", "admission_id",
        "action_sha256", "probe_sha256", "policy_consumption_sha256",
        "measured_successes", "sample_count", "measured_verdict")}
    payload.update(receipt_sha256=receipt["receipt_sha256"],
                   canonical_verify=False, learn_authorized=False,
                   production_authorized=False)
    doc = {"source": SOURCE, "external_id": "E33-VERIFY-" + run_id,
           "claim": "Measured disposable LAB proxy state after action",
           "confidence": 0.0, "provenance": {"synthetic": True, "run_id": run_id},
           "payload": payload}

    def readback():
        items = get_ingestion_evidence(evidence_port, run_id)["items"]
        refs = index_references(items)
        require(all(refs.get(k) == v for k, v in original.items()),
                "original Evidence changed")
        extra = [row for row in items if row["evidence_id"] not in original]
        require(len(extra) <= 1, "unexpected Evidence corpus")
        if not extra:
            return None
        row = extra[0]
        require(all(row.get(k) == v for k, v in doc.items())
                and row.get("payload_hash") == digest(payload),
                "foreign post-action Evidence")
        return validated_reference(row)

    ref = readback()
    if ref is None:
        written = validated_reference(post_legacy_evidence_json(evidence_port, doc))
        ref = readback()
        require(ref == written, "post-action Evidence publication unconfirmed")
    require(ref is not None, "post-action Evidence missing")
    return {"classification": "V3_E33_POST_ACTION_EVIDENCE_ONLY",
            "run_id": run_id, "receipt_sha256": receipt["receipt_sha256"],
            "evidence": ref, "canonical_verify": False,
            "learn_authorized": False, "production_authorized": False}


def reconcile_persisted_measurement(connect_core, run_id, *, evidence_port, enabled=False):
    """Resume publication only, without invoking Temporal, Policy or a Worker.

    Require a committed Core receipt and matching measurement timeline before
    attempting any Evidence write. Serialize concurrent reconciliations on
    the existing Run row. A failed publication may be reconciled again by
    reading the same immutable receipt; never replay the physical effect.
    """
    require(enabled is True and callable(connect_core), "private LAB reconciliation disabled")
    import re
    from core.v3_e33_verify_receipt import project_lab_verify_receipt
    require(type(run_id) is str and re.fullmatch(r"RUN-[A-F0-9]{16}", run_id),
            "canonical LAB Run required")
    with connect_core() as conn:
        with conn.transaction():
            locked = conn.execute("select run_id from aiops.runs where run_id=%s for update",
                                  (run_id,)).fetchone()
            require(locked is not None, "unknown Run")
            projection = project_lab_verify_receipt(conn, run_id, authorized_tenant="synthetic-demo")
            require(projection is not None and projection["timeline_recorded"] is True,
                    "committed measurement timeline required")
            result = publish_measurement(conn, run_id, evidence_port=evidence_port, enabled=True)
            require(result["receipt_sha256"] == projection["receipt_sha256"],
                    "reconciliation receipt mismatch")
            return result
