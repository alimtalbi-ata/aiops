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
