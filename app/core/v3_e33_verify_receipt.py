"""Private E33 LAB measurement receipt, not a canonical stage transition.

Caller must supply a trusted read_verify_context result, never HTTP request data.
Use the existing command receipt table. Preserve CREATED/v1 until a separately
qualified canonical transition can consume this receipt.
"""
import hashlib
import json
import re

from core.v3_n8n_admission import project_admission, read_admission_row


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode("ascii")).hexdigest()


def persist_lab_verify_receipt(conn, proof):
    """Atomically persist one immutable LAB receipt per Run using a psycopg connection."""
    if type(proof) is not dict:
        raise ValueError("trusted context required")
    # Freeze caller-owned values before validating or writing.
    encoded = json.dumps(proof, sort_keys=True, allow_nan=False)
    if len(encoded.encode()) > 65536:
        raise ValueError("receipt too large")
    proof = json.loads(encoded)
    rid = proof.get("run_id")
    if (type(rid) is not str or not re.fullmatch(r"RUN-[A-F0-9]{16}", rid)
        or proof.get("classification") != "V3_E33_DISPOSABLE_VERIFY_INPUT_ONLY"
        or any(proof.get(k) is not False for k in ("canonical_verify", "core_written",
            "production_authorized", "post_action_evidence_published"))
        or proof.get("core_status") != "CREATED" or proof.get("core_version") != 1
        or type(proof.get("sample_count")) is not int or proof["sample_count"] != 5
        or type(proof.get("measured_successes")) is not int
        or not 0 <= proof["measured_successes"] <= 5
        or proof.get("measured_verdict") != ("RECOVERED" if proof["measured_successes"] == 5 else "NOT_RECOVERED")
        or any(type(proof.get(k)) is not str or not re.fullmatch("[a-f0-9]{64}", proof[k])
               for k in ("action_sha256", "probe_sha256", "policy_consumption_sha256",
                         "core_admission_sha256", "review_record_sha256", "evidence_record_sha256"))
        or type(proof.get("original_evidence")) is not list or len(proof["original_evidence"]) != 4):
        raise ValueError("unqualified LAB context")
    key = "E33-LAB-VERIFY:" + rid
    response = {"classification": "V3_E33_PERSISTED_LAB_MEASUREMENT_ONLY",
                "proof": proof, "receipt_sha256": _digest(proof),
                "canonical_verify": False, "learn_authorized": False,
                "production_authorized": False}
    with conn.transaction():
        locked = conn.execute("select run_id from aiops.runs where run_id=%s for update", (rid,)).fetchone()
        if locked is None:
            raise ValueError("unknown Run")
        core = project_admission(rid, read_admission_row(conn, rid))
        if core["incident_id"] != proof.get("incident_id") or core["mode"] != "DEMO" or _digest(core) != proof["core_admission_sha256"]:
            raise ValueError("foreign incident or mode")
        existing = conn.execute("select run_id,command,response from aiops.command_receipts where idempotency_key=%s", (key,)).fetchone()
        if existing is not None:
            if tuple(existing) != (rid, "E33_LAB_VERIFY_RECEIPT", response):
                raise ValueError("conflicting receipt")
            return response
        conn.execute("insert into aiops.command_receipts(receipt_id,run_id,idempotency_key,command,response) values (%s,%s,%s,%s,%s::jsonb)",
                     (key, rid, key, "E33_LAB_VERIFY_RECEIPT", json.dumps(response, allow_nan=False)))
    return response


def read_lab_verify_receipt(conn, run_id):
    """Read the persisted measurement for a private operator projection.

    No action authority, stage transition or Learn eligibility is inferred.
    Caller must enforce tenant access before invoking this reader.
    """
    if type(run_id) is not str or not re.fullmatch(r"RUN-[A-F0-9]{16}", run_id):
        raise ValueError("invalid Run")
    row = conn.execute(
        "select run_id,command,response from aiops.command_receipts where idempotency_key=%s",
        ("E33-LAB-VERIFY:" + run_id,),
    ).fetchone()
    if row is None:
        return None
    rid, command, receipt = row
    if (rid != run_id or command != "E33_LAB_VERIFY_RECEIPT"
        or type(receipt) is not dict
        or receipt.get("classification") != "V3_E33_PERSISTED_LAB_MEASUREMENT_ONLY"
        or any(receipt.get(k) is not False for k in ("canonical_verify","learn_authorized","production_authorized"))
        or type(receipt.get("proof")) is not dict
        or receipt["proof"].get("run_id") != run_id
        or receipt.get("receipt_sha256") != _digest(receipt["proof"])):
        raise ValueError("invalid persisted receipt")
    return receipt


def project_lab_verify_receipt(conn, run_id, *, authorized_tenant):
    """Private projection for an already authenticated and authorized LAB reader.

    The tenant argument must come from the trusted authorization layer.
    No approval grant, action authority, or incident closure is implied.
    """
    if authorized_tenant != "synthetic-demo":
        raise ValueError("LAB tenant required")
    core = project_admission(run_id, read_admission_row(conn, run_id))
    receipt = read_lab_verify_receipt(conn, run_id)
    if receipt is None:
        return None
    proof = receipt["proof"]
    if (proof.get("incident_id") != core["incident_id"]
        or proof.get("core_admission_sha256") != _digest(core)
        or proof.get("sample_count") != 5
        or type(proof.get("measured_successes")) is not int
        or not 0 <= proof["measured_successes"] <= 5
        or proof.get("measured_verdict") != ("RECOVERED" if proof["measured_successes"] == 5 else "NOT_RECOVERED")):
        raise ValueError("inconsistent historical LAB receipt")
    event = conn.execute(
        "select payload from aiops.run_events where run_id=%s and event_key=%s",
        (run_id,"e33-lab-measurement:"+run_id),
    ).fetchone()
    if event is not None:
        expected = {"classification":"E33_LAB_MEASUREMENT_RECORDED_ONLY",
                    "run_id":run_id,"incident_id":core["incident_id"],
                    "receipt_sha256":receipt["receipt_sha256"],
                    "measured_successes":proof["measured_successes"],"sample_count":5,
                    "measured_verdict":proof["measured_verdict"],
                    "canonical_verify":False,"learn_authorized":False,"production_authorized":False}
        if event[0] != expected:
            raise ValueError("inconsistent measurement timeline")
    return {"timeline_recorded":event is not None,
            "classification":"V3_E33_LAB_VERIFY_OPERATOR_PROJECTION_ONLY",
            "run_id":run_id,"incident_id":core["incident_id"],
            "measured_successes":proof["measured_successes"],"sample_count":5,
            "measured_verdict":proof["measured_verdict"],
            "receipt_sha256":receipt["receipt_sha256"],
            "canonical_verify":False,"learn_authorized":False,
            "production_authorized":False}
