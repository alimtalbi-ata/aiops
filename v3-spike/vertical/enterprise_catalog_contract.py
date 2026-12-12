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
    links=campaign_crosswalk()
    # Discovery coverage is derived from the canonical crosswalk, not a
    # claim about deployment inventory, incident observations or execution.
    coverage={}
    for row in items:
        d=coverage.setdefault(row["domain"],{"documented_types":0,"modeled_types":0,"modeled_scenarios":0})
        d["documented_types"]+=1
    domains={r["incident_type"]:r["domain"] for r in items}
    modeled=set()
    for campaign,scenario_rows in links.items():
        for link in scenario_rows:
            ident=link["incident_type"]
            if ident is not None:
                coverage[domains[ident]]["modeled_scenarios"]+=1
                modeled.add(ident)
    for ident in modeled:
        coverage[domains[ident]]["modeled_types"]+=1
    summary=[{"domain":domain,**counts,
              "types_without_modeled_link":counts["documented_types"]-counts["modeled_types"]}
             for domain,counts in sorted(coverage.items())]
    from novashop_lab import catalog as novashop_catalog, topology as novashop_topology, topology_impact
    return {"schema":"enterprise-discovery/v1","items":items,
            "novashop_lab":{"classification":"LAB_SCENARIO_DEFINITIONS_ONLY","scenarios":novashop_catalog(),"topology":novashop_topology(),"impact_links":[topology_impact(row["scenario_id"]) for row in novashop_catalog()],"action_authorized":False,"production_authorized":False,"runtime_qualification_attested":False},
            "asset_types":sorted({r["asset_type"] for r in items}),
            "inventory_authority":False,
            "storage_reference":storage_catalog(),"datacenter_scenarios":definitions(),
            "scenario_links_by_campaign":links,
            "coverage":{"classification":"DOCUMENTATION_AND_MODELED_LINKS_ONLY",
                        "runtime_qualification_attested":False,"inventory_authority":False,
                        "action_authorized":False,"production_authorized":False,
                        "operational_decision":"DENY","by_domain":summary}}
