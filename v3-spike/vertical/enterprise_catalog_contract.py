"""Read-only catalog projection, not an inventory or execution authority."""
from enterprise_incident_portfolio import list_enterprise_incidents
from storage_vendor_catalog import storage_catalog

def catalog_projection():
    from enterprise_datacenter_scenarios import definitions
    from enterprise_scenario_crosswalk import campaign_crosswalk
    rows=list_enterprise_incidents()
    items=[]
    for row in rows:
        items.append({
            "incident_type":row["incident_type"],
            "domain":row["domain"],
            "asset_type":row["asset_type"],
            "signal":row["signal"],
            "maturity":row["maturity"],
            "candidate":row.get("candidate"),
            "verification":row.get("verification"),
            "action_authorized":False,
            "production_authorized":False,
            "operational_decision":"DENY",
        })
    return {"schema":"enterprise-discovery/v1","items":items,
            "asset_types":sorted({r["asset_type"] for r in items}),
            "inventory_authority":False,
            "storage_reference":storage_catalog(),"datacenter_scenarios":definitions(),
            "scenario_links_by_campaign":campaign_crosswalk()}
