"""Unified discovery catalog; not a Policy registry."""
from incident_portfolio import list_incident_types
from datacenter_incident_catalog import list_datacenter_incidents

def list_enterprise_incidents(domain=None):
    rows=list_incident_types()+list_datacenter_incidents()
    ids=[r["incident_type"] for r in rows]
    if len(ids)!=len(set(ids)):
        raise ValueError("duplicate incident type")
    if any(r["action_authorized"] is not False or r["production_authorized"] is not False or r["operational_decision"]!="DENY" for r in rows):
        raise ValueError("catalog must not grant authority")
    return sorted((r for r in rows if domain is None or r["domain"]==domain),key=lambda r:r["incident_type"])

def get_enterprise_incident(incident_type):
    for row in list_enterprise_incidents():
        if row["incident_type"]==incident_type:
            return row
    raise ValueError("unknown incident type")
