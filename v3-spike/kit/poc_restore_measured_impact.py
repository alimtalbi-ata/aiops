"""Read-only measured application impact proof for the two real LAB incidents."""
import hashlib
import json
from decimal import Decimal
import re


def require(ok):
    if not ok:
        raise ValueError("measured impact restore mismatch")


def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False)


def verify(query, measured, observation_proof):
    require(observation_proof["result"]=="PASS" and observation_proof["observations"]==4)
    obs={x["run_id"]:x for x in observation_proof["runs"]}
    require(len(obs)==len(measured["incidents"])==2)
    result=[]
    for ep in measured["incidents"]:
        rid,iid,app,root=(ep[k] for k in ("run_id","incident_id","application","resource"))
        require(re.fullmatch(r"RUN-[A-F0-9]{16}",rid) and rid in obs
                and obs[rid]["incident_id"]==iid)
        asset={"NODE-CI-ROOT":"NODE-CI-ENT-ASSET-PAR","NODE-CI-ENT-ASSET-LYO":"NODE-CI-ENT-ASSET-LYO"}[root]
        phases=obs[rid]["observation_evidence"]
        refs={eid:ep["evidence_sha256"][eid] for eid in phases.values()}
        rows=json.loads(query("SELECT coalesce(jsonb_agg(to_jsonb(a) ORDER BY assessment_id),'[]')::text "
                              "FROM aiops.impact_assessments a WHERE run_id='"+rid+"';"))
        require(type(rows) is list and len(rows)==1)
        row=rows[0]
        reason=json.loads(row["rationale"])
        expected_id="IMP-"+hashlib.sha256(canonical([rid,app,asset,root]).encode()).hexdigest()[:32]
        require(row["assessment_id"]==expected_id and row["run_id"]==rid and row["incident_id"]==iid
                and row["service_id"]==app and row["impact_state"]=="UNKNOWN" and row["score"]==0
                and row["evidence_ids"]==sorted(refs) and reason["classification"]=="V3_LAB_MEASURED_APPLICATION_IMPACT"
                and reason["asset_id"]==asset and reason["resource"]==root and reason["application_id"]==app
                and Decimal(reason["baseline_ms"])==Decimal(str(ep["baseline_ms"]))
                and Decimal(reason["incident_ms"])==Decimal(str(ep["incident_ms"]))
                and reason["latency_regression_observed"] is True and reason["score_semantics"]=="NOT_EVALUATED"
                and reason["business_impact"]=="UNKNOWN" and reason["causality_established"] is False
                and reason["production_authorized"] is False and reason["evidence_sha256"]==refs)
        result.append({"run_id":rid,"assessment_id":expected_id,"evidence_sha256":refs,
                       "row_sha256":hashlib.sha256(canonical(row).encode()).hexdigest()})
    return {"result":"PASS","assessments":2,"runs":result,"production_authorized":False}
