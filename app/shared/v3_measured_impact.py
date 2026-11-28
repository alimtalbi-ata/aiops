"""Measured LAB application impact assessment; no business outage or SLA claim."""
from collections import defaultdict
from decimal import Decimal
import hashlib
import json
import re
from shared.v3_measured_observations import canonical


def project(rid,iid,observations):
    groups=defaultdict(dict)
    for row in observations:
        oid,asset,metric,value,unit,at,status,eid,payload=row
        scope=payload["enterprise"]
        app=scope.get("application_id")
        if app is None:
            continue
        if not isinstance(app,str) or not re.fullmatch(r"NODE-CI-ENT-[A-Z0-9-]{1,80}",app):
            raise ValueError("invalid measured application")
        if payload["run_id"]!=rid or payload["incident_id"]!=iid or payload["production_authorized"] is not False:
            raise ValueError("foreign observation")
        phases=groups[(app,asset,payload["resource"])]
        phase=payload["phase"]
        if phase in phases:
            raise ValueError("ambiguous measured impact phase")
        phases[phase]=row
    result=[]
    for (app,asset,resource),phases in sorted(groups.items()):
        if not {"baseline","incident"}<=set(phases):
            continue
        b,i=phases["baseline"],phases["incident"]
        if b[5]>i[5] or b[7]==i[7]:
            raise ValueError("invalid measured impact chronology")
        # No SLA/business availability measurement exists. UNKNOWN is the actual
        # assessment; schema requires score, so zero means NOT_EVALUATED, not no impact.
        reason={"classification":"V3_LAB_MEASURED_APPLICATION_IMPACT",
                "asset_id":asset,"resource":resource,"application_id":app,
                "baseline_ms":str(b[3]),"incident_ms":str(i[3]),
                "latency_regression_observed":i[3]>=2*b[3],
                "score_semantics":"NOT_EVALUATED","business_impact":"UNKNOWN",
                "causality_established":False,"production_authorized":False,
                "evidence_sha256":{r[7]:r[8]["evidence_sha256"] for r in (b,i)}}
        aid="IMP-"+hashlib.sha256(canonical([rid,app,asset,resource]).encode()).hexdigest()[:32]
        result.append((aid,rid,iid,app,"UNKNOWN",Decimal(0),canonical(reason),sorted([b[7],i[7]])))
    return sorted(result,key=lambda r:r[0])


def persist(c,rid,rows,*,replay):
    # This function is called under the locked DEMO run transaction.
    existing=c.execute("select assessment_id,run_id,incident_id,service_id,impact_state,score,rationale,evidence_ids "
                       "from aiops.impact_assessments where run_id=%s order by assessment_id",(rid,)).fetchall()
    if replay:
        if [tuple(r) for r in existing]!=rows:
            raise ValueError("impact replay mismatch or migration required")
        return
    if existing:
        raise ValueError("orphan impact assessment")
    for row in rows:
        app=row[3]
        reason=json.loads(row[6])
        asset,root=reason["asset_id"],reason["resource"]
        # Match the existing enterprise graph: application depends on root,
        # and root is either its asset itself or the service hosted by it.
        linked=c.execute("select 1 from aiops.twin_nodes a join aiops.twin_nodes n on n.node_id=%s "
                         "where a.node_id=%s and a.type='application' and n.type='asset' "
                         "and exists(select 1 from aiops.twin_edges where source_id=a.node_id and target_id=%s and relation_type='depends_on') "
                         "and (%s=%s or exists(select 1 from aiops.twin_edges where source_id=n.node_id and target_id=%s and relation_type='hosts'))",
                         (asset,app,root,asset,root,root)).fetchone()
        if not linked:
            raise ValueError("unverified measured application topology")
        c.execute("insert into aiops.impact_assessments(assessment_id,run_id,incident_id,service_id,impact_state,score,rationale,evidence_ids) "
                  "values(%s,%s,%s,%s,%s,%s,%s,%s)",(*row[:7],canonical(row[7])))
