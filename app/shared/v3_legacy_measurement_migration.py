"""Offline legacy synthetic measurement inventory and explicit repair.

No database connection, Policy invocation or HTTP endpoint is provided here.
Inventory requires repeatable-read READ ONLY; repair requires SERIALIZABLE,
a locked run and a previously reviewed exact plan SHA. Caller owns commit.
"""
import re
import hashlib
import hmac
from shared.v3_measured_observations import canonical
from shared.v3_measured_observations import persist as verify_observations
from shared.v3_measured_impact import persist as verify_impacts


def classify(expected, actual):
    """Only complete absence or the exact expected identity set is eligible."""
    if len(set(expected)) != len(expected) or len(set(actual)) != len(actual):
        raise ValueError("duplicate projection identity")
    if set(expected) == set(actual):
        return "EXACT"
    if expected and not actual:
        return "MISSING"
    raise ValueError("partial or foreign projection")


def plan(c,rid,observations,impacts,gate_sha256):
    if (c.execute("show transaction_read_only").fetchone()[0] != "on"
            or c.execute("show transaction_isolation").fetchone()[0] not in ("repeatable read","serializable")):
        raise ValueError("read-only stable snapshot required")
    return _inventory(c,rid,observations,impacts,gate_sha256)


def _inventory(c,rid,observations,impacts,gate_sha256):
    if not re.fullmatch(r"RUN-[A-F0-9]{16}",rid) or not re.fullmatch(r"[a-f0-9]{64}",gate_sha256):
        raise ValueError("invalid verified gate identity")
    eids=[r[7] for r in observations]
    existing=c.execute("select observation_id from aiops.observations where payload->>'run_id'=%s or evidence_id=any(%s) order by observation_id limit 21",(rid,eids)).fetchall()
    existing_impacts=c.execute("select assessment_id from aiops.impact_assessments where run_id=%s order by assessment_id limit 21",(rid,)).fetchall()
    os=classify([r[0] for r in observations],[r[0] for r in existing])
    ims=classify([r[0] for r in impacts],[r[0] for r in existing_impacts])
    if os=="MISSING" and ims=="EXACT" and impacts:
        raise ValueError("impact without verified observations")
    if os=="EXACT":
        verify_observations(c,observations,replay=True)
    if ims=="EXACT":
        verify_impacts(c,rid,impacts,replay=True)
    result={"classification":"V3_LEGACY_MEASUREMENT_MIGRATION_PLAN","run_id":rid,
            "verified_gate_sha256":gate_sha256,"observations":os,"impacts":ims,
            "expected_observations":len(observations),"expected_impacts":len(impacts),
            "missing_observations":len(observations) if os=="MISSING" else 0,
            "missing_impacts":len(impacts) if ims=="MISSING" else 0,
            "result":"REVIEW_REQUIRED" if "MISSING" in (os,ims) else "NO_REPAIR_NEEDED",
            "topology_recheck_required":ims=="MISSING","writes_performed":False,
            "production_authorized":False,
            "observation_ids":sorted(r[0] for r in observations),
            "assessment_ids":sorted(r[0] for r in impacts)}
    result["plan_sha256"]=hashlib.sha256(canonical(result).encode()).hexdigest()
    return result


def inspect_run(c,rid):
    if not isinstance(rid,str) or not re.fullmatch(r"RUN-[A-F0-9]{16}",rid):
        raise ValueError("invalid run")
    if (c.execute("show transaction_read_only").fetchone()[0] != "on"
            or c.execute("show transaction_isolation").fetchone()[0] not in ("repeatable read","serializable")):
        raise ValueError("read-only stable snapshot required")
    run=c.execute("select r.mode,r.scenario_id,r.incident_id,i.synthetic,i.severity,i.source,i.payload "
                  "from aiops.runs r join aiops.incidents i on i.incident_id=r.incident_id "
                  "where r.run_id=%s and r.mode='DEMO' and r.scenario_id='CI-INGEST' and i.synthetic=true",(rid,)).fetchone()
    gate=c.execute("select evidence_ids from aiops.gates where run_id=%s and stage='POLICY'",(rid,)).fetchone()
    if not run or not gate:
        raise ValueError("verified synthetic gate required")
    # Same authoritative receipt, Evidence and scope checks as normal replay.
    from core.main import _record_ingestion_policy_gate
    return _record_ingestion_policy_gate(c,rid,run,{"stage":"POLICY","evidence_ids":gate[0]},legacy_plan=True)


def _require_repair_transaction(c):
    if (c.execute("show transaction_read_only").fetchone()[0] != "off"
            or c.execute("show transaction_isolation").fetchone()[0] != "serializable"):
        raise ValueError("writable serializable repair transaction required")


def repair(c,rid,observations,impacts,gate_sha256,expected_plan_sha256):
    """Internal: only called from verified gate replay under run lock/savepoint."""
    _require_repair_transaction(c)
    if not isinstance(expected_plan_sha256,str) or not re.fullmatch(r"[a-f0-9]{64}",expected_plan_sha256):
        raise ValueError("reviewed plan SHA required")
    before=_inventory(c,rid,observations,impacts,gate_sha256)
    if not hmac.compare_digest(before["plan_sha256"],expected_plan_sha256):
        raise ValueError("stale or different migration plan")
    if before["result"]!="REVIEW_REQUIRED":
        raise ValueError("no missing projections to repair")
    audit_path="/internal/migrations/v3-measurement/"+rid
    if c.execute("select 1 from aiops.api_audit where path=%s limit 1",(audit_path,)).fetchone():
        raise ValueError("previous repair exists; manual investigation required")
    if before["observations"]=="MISSING":
        verify_observations(c,observations,replay=False)
    if before["impacts"]=="MISSING":
        verify_impacts(c,rid,impacts,replay=False)
    after=_inventory(c,rid,observations,impacts,gate_sha256)
    if after["result"]!="NO_REPAIR_NEEDED":
        raise ValueError("repair readback mismatch")
    from shared.ids import new
    audit_id=new("AUD")
    record={"classification":"V3_LEGACY_MEASUREMENT_REPAIR","run_id":rid,
            "reviewed_plan_sha256":expected_plan_sha256,"verified_gate_sha256":gate_sha256,
            "verified_after_plan_sha256":after["plan_sha256"],
            "observations_inserted":before["missing_observations"],
            "impacts_inserted":before["missing_impacts"],
            "observation_ids":before["observation_ids"] if before["observations"]=="MISSING" else [],
            "assessment_ids":before["assessment_ids"] if before["impacts"]=="MISSING" else [],
            "result":"VERIFIED_IN_TRANSACTION","production_authorized":False}
    record["record_sha256"]=hashlib.sha256(canonical(record).encode()).hexdigest()
    c.execute("insert into aiops.api_audit(audit_id,method,path,actor,request_id,status_code,payload) "
              "values(%s,'OFFLINE',%s,'internal-synthetic-measurement-migration',%s,200,%s)",
              (audit_id,audit_path,expected_plan_sha256,canonical(record)))
    saved=c.execute("select audit_id,method,actor,request_id,status_code,payload "
                    "from aiops.api_audit where path=%s limit 2",(audit_path,)).fetchall()
    if len(saved)!=1 or tuple(saved[0][:5])!=(audit_id,"OFFLINE","internal-synthetic-measurement-migration",expected_plan_sha256,200) or canonical(saved[0][5])!=canonical(record):
        raise ValueError("migration audit readback mismatch")
    # Only the caller can attest a successful outer commit.
    return {**record,"audit_id":audit_id,"committed":False}


def repair_run(c,rid,expected_plan_sha256):
    """Explicit offline operation; no auto repair on normal replay or startup."""
    if not isinstance(rid,str) or not re.fullmatch(r"RUN-[A-F0-9]{16}",rid):
        raise ValueError("invalid run")
    _require_repair_transaction(c)
    if not isinstance(expected_plan_sha256,str) or not re.fullmatch(r"[a-f0-9]{64}",expected_plan_sha256):
        raise ValueError("reviewed plan SHA required")
    # Outer caller controls the transaction; savepoint rolls back all inserts
    # even if caller catches an error. Serialize with ordinary Policy replay.
    with c.transaction():
        run=c.execute("select r.mode,r.scenario_id,r.incident_id,i.synthetic,i.severity,i.source,i.payload "
                      "from aiops.runs r join aiops.incidents i on i.incident_id=r.incident_id "
                      "where r.run_id=%s and r.mode='DEMO' and r.scenario_id='CI-INGEST' and i.synthetic=true "
                      "for update of r",(rid,)).fetchone()
        gate=c.execute("select evidence_ids from aiops.gates where run_id=%s and stage='POLICY'",(rid,)).fetchone()
        if not run or not gate:
            raise ValueError("verified synthetic gate required")
        from core.main import _record_ingestion_policy_gate
        return _record_ingestion_policy_gate(c,rid,run,{"stage":"POLICY","evidence_ids":gate[0]},
                                             legacy_repair_sha=expected_plan_sha256)
