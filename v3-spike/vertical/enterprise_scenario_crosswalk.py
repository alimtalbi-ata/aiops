"""Explicit semantic links; never equate modeled scenarios with observed incidents."""
from enterprise_catalog_v2 import BY_ID
from enterprise_incident_portfolio import get_enterprise_incident

LINKS={
    "POD_CRASH_LOOP":"K8S_CRASHLOOP",
    "DNS_FAILURE":"DNS_SERVFAIL",
    "LB_UNHEALTHY":"LB_POOL_DEGRADED",
    "FIREWALL_DENIAL":"FIREWALL_FLOW_DENIED",
    "BROKER_BACKLOG":"QUEUE_BACKLOG",
    "VPN_TUNNEL_LOSS":"VPN_TUNNEL_DOWN",
    "K8S_CAPACITY":"K8S_UNSCHEDULABLE",
    "OBJECT_STORAGE_ERRORS":"OBJECT_API_ERRORS",
}

def scenario_crosswalk():
    result=[]
    for scenario_id in sorted(BY_ID):
        incident_type=LINKS.get(scenario_id)
        if incident_type is not None:
            get_enterprise_incident(incident_type)
        result.append(dict(scenario_id=scenario_id,incident_type=incident_type,
                           relationship="RELATED_NOT_EQUIVALENT" if incident_type else "UNMAPPED",
                           classification="MODEL_GENERATED",action_authorized=False,
                           production_authorized=False,operational_decision="DENY"))
    if not set(LINKS)<=set(BY_ID):
        raise ValueError("unknown scenario link")
    return result


def bind_modeled_timeline(timeline, *, run_id, incident_id, root):
    """Project actual read-back V2 scenario records, never measured outages.

    The caller is Graph.project over independently verified Core/Evidence.
    Group by logical scenario and tick, not by an inferred incident type.
    Missing phases remain explicit; do not silently fill from the catalogue.
    """
    import enterprise_catalog_v2 as v2
    import enterprise_datacenter_scenarios as v3
    return (_bind(timeline,run_id,incident_id,root,v2,LINKS,"expanded-enterprise-v2","expanded-v2")
            + _bind(timeline,run_id,incident_id,root,v3,{i:i for i in v3.BY_ID},v3.SOURCE,v3.PREFIX))


def _bind(timeline,run_id,incident_id,root,catalog,links,source,prefix):
    from datetime import datetime, timedelta
    VERSION,ASSET_TYPES,validate_metadata,by_id=catalog.VERSION,catalog.ASSET_TYPES,catalog.validate_metadata,catalog.BY_ID
    from enterprise_context import P, digest, normalize
    from evidence_retrieval import index_references
    phases={"baseline":("metric",-30),"incident":("metric",0),"log":("log",1),"event":("event",2)}
    groups={}
    modeled=[row for row in timeline if row.get("scenario",{}).get("campaign")==VERSION]
    if not modeled:return []
    index_references(modeled)
    for row in modeled:
        meta=row["scenario"]
        ident=meta["scenario_id"];tick=meta["tick"];phase=meta["phase"]
        if phase not in phases:raise ValueError("unrecognized scenario phase")
        kind,offset=phases[phase]
        if (row["source"]!=kind+":"+source or row["resource"]!=root
                or row["event_id"]!=f"{prefix}-{tick}-{ident.lower()}-{phase}"
                or row["asset_id"]!=root or root!=P+by_id[ident][1]
                or "observation" in row or "measurement" in row or "telemetry" in row):
            raise ValueError("unverified modeled scenario binding")
        scope={k:row[k] for k in ("asset_id","occurred_at","scenario","message") if k in row}
        validate_metadata(meta,kind,normalize(scope,kind))
        at=datetime.strptime(row["occurred_at"],"%Y-%m-%dT%H:%M:%SZ")
        anchor=(at-timedelta(seconds=offset)).strftime("%Y-%m-%dT%H:%M:%SZ")
        group=groups.setdefault((ident,tick),{"anchor":anchor,"phases":{}})
        if group["anchor"]!=anchor or phase in group["phases"]:
            raise ValueError("conflicting modeled scenario window")
        group["phases"][phase]={"phase":phase,"evidence_id":row["evidence_id"],
            "payload_hash":row["payload_hash"],"occurred_at":row["occurred_at"],"value":meta["value"]}
    result=[]
    for (ident,tick),group in sorted(groups.items()):
        definition=by_id[ident]
        link=links.get(ident)
        if link is not None:get_enterprise_incident(link)
        observed=group["phases"]
        missing=[phase for phase in phases if phase not in observed]
        binding={"classification":"MODEL_GENERATED_SCENARIO_READBACK",
            "run_id":run_id,"incident_id":incident_id,"root":root,"asset_type":ASSET_TYPES[root],
            "scenario_id":ident,"tick":tick,"related_incident_type":link,
            "relationship":"RELATED_NOT_EQUIVALENT" if link else "UNMAPPED",
            "state":"INCOMPLETE" if missing else "COMPLETE_MODELED_WINDOW",
            "metric":definition[3],"unit":definition[4],
            "phases":[observed[p] for p in phases if p in observed],"missing_phases":missing,
            "measurement_performed":False,"observed_outage_established":False,
            "causality_established":False,"action_authorized":False,
            "production_authorized":False,"operational_decision":"DENY","worker_submission":None}
        result.append({**binding,"binding_sha256":digest(binding)})
    return result
