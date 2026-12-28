"""Optional modeled datacenter scenarios; no vendor connection or remediation authority."""
from enterprise_context import P,digest
from enterprise_catalog_v2 import batch as generate,validate_metadata as validate
from enterprise_incident_portfolio import get_enterprise_incident

VERSION="ENTERPRISE_DATACENTER_V3"
SOURCE="datacenter-enterprise-v3"
PREFIX="datacenter-v3"
ASSETS=[["ESXI-PAR","esxi_host","Paris ESXi host","PAR"],["NOVA-LYO","nova_compute","Lyon OpenStack compute","LYO"],["NEUTRON-LYO","virtual_network","Lyon OpenStack network","LYO"],["SAN-PAR","san_path","Paris SAN path","PAR"],["NAS-LYO","nas_share","Lyon NAS share","LYO"],["OBJPOOL-LYO","object_pool","Lyon object pool","LYO"]]
EDGES=[["INFRA-PAR","ESXI-PAR","contains"],["APP-PAY","ESXI-PAR","requires"],["INFRA-LYO","NOVA-LYO","contains"],["APP-HR","NOVA-LYO","requires"],["INFRA-LYO","NEUTRON-LYO","contains"],["APP-HR","NEUTRON-LYO","requires"],["INFRA-PAR","SAN-PAR","contains"],["APP-PAY","SAN-PAR","requires"],["INFRA-LYO","NAS-LYO","contains"],["APP-HR","NAS-LYO","requires"],["INFRA-LYO","OBJPOOL-LYO","contains"],["APP-HR","OBJPOOL-LYO","requires"]]
# Preserve the V2 row layout to reuse the existing validation and generation engine.
SCENARIOS=[["ESXI_HOST_DOWN","ESXI-PAR","availability","host_health","binary",1,0,None,"Inspect host heartbeat and cluster state","Independent host heartbeat restored"],["NOVA_COMPUTE_DOWN","NOVA-LYO","availability","service_health","binary",1,0,None,"Compare compute heartbeat and instance placement","Compute service heartbeat restored"],["NEUTRON_NETWORK_FAILURE","NEUTRON-LYO","connectivity","probe_loss_pct","percent",0,100,None,"Check network agent and tenant-scoped connectivity","Independent network probe loss returns to zero"],["SAN_MULTIPATH_DEGRADED","SAN-PAR","storage","active_paths","count",4,1,None,"Compare multipath state and fabric errors","Expected paths and independent I/O restored"],["NAS_QUOTA_EXHAUSTION","NAS-LYO","capacity","quota_free_bytes","bytes",1073741824,0,None,"Check share quota and client I/O","Fresh quota and client write checks succeed"],["LB_SATURATION","LB-PAR","capacity","active_connections","count",120,10000,None,"Compare pool health and connection limits","Fresh connection and service probes recover"],["FIREWALL_SESSION_FULL","FW-PAR","capacity","session_utilization_pct","percent",25,100,None,"Inspect session limits and scoped flow telemetry","Session utilization and allowed test flow recover"],["OBJECT_CAPACITY","OBJPOOL-LYO","capacity","usable_bytes","bytes",10737418240,0,None,"Check usable capacity and object integrity","Fresh capacity and object PUT/GET checks succeed"]]
# Preserve the deterministic E14 V1 profiles and their historical replay.
# New facilities cases are opt-in guided scenarios, not automatic fault actions.
LEGACY_SCENARIOS=tuple(SCENARIOS)
FACILITIES_ASSETS=[
    ["SITEPOWER-PAR","site_power","Paris site supply","PAR"],
    ["UPS-PAR","ups","Paris rack UPS","PAR"],
    ["PDU-PAR","pdu","Paris rack PDU","PAR"],
    ["PSU-PAR","power_supply","Paris ESXi power supply pair","PAR"],
    ["COOLING-PAR","cooling","Paris rack cooling","PAR"],
]
FACILITIES_EDGES=[
    *[["INFRA-PAR",row[0],"contains"] for row in FACILITIES_ASSETS],
    ["UPS-PAR","SITEPOWER-PAR","requires"],
    ["PDU-PAR","UPS-PAR","requires"],
    ["PSU-PAR","PDU-PAR","requires"],
    ["ESXI-PAR","PSU-PAR","requires"],
    ["ESXI-PAR","COOLING-PAR","requires"],
]
FACILITIES_SCENARIOS=[
    ["UPS_BATTERY_DEGRADED","UPS-PAR","power","battery_health","percent",100,25,None,
     "Compare battery health and load with runtime reserve; distinguish degraded reserve from an outage",
     "Independent battery test and runtime reserve within thresholds"],
    ["UPS_ON_BATTERY","UPS-PAR","power","input_power_available","binary",1,0,None,
     "Inspect input and output telemetry independently; battery transfer can preserve application availability",
     "Input power and output stability independently verified"],
    ["PDU_OUTLET_FAILURE","PDU-PAR","power","outlet_power_watts","watts",310,0,None,
     "Compare outlet state, load, and alternate feed; zero watts alone does not establish a downstream outage",
     "Outlet load and downstream service health independently verified"],
    ["PSU_REDUNDANCY_LOSS","PSU-PAR","power","healthy_power_supplies","count",2,1,None,
     "Compare both PSU health indicators and redundant feeds; check actual host heartbeat separately",
     "Both power supplies and independent host health verified"],
    ["SITE_POWER_LOSS","SITEPOWER-PAR","power","site_power_available","binary",1,0,None,
     "Check site supply, UPS output and reserve; do not infer application failure from upstream power loss",
     "Site supply and downstream independent service probes stable"],
    ["COOLING_FAILURE","COOLING-PAR","thermal","rack_temperature_celsius","celsius",24,39,None,
     "Compare inlet temperature, cooling telemetry and host thermal alarms; verify service health independently",
     "Fresh rack inlet temperature and host health within limits"],
]
ASSETS+=FACILITIES_ASSETS
EDGES+=FACILITIES_EDGES
SCENARIOS+=FACILITIES_SCENARIOS
FACILITIES_MESSAGES={
    "UPS_BATTERY_DEGRADED":("UPS-PAR battery health 25%; runtime reserve below reference",
                            "Battery reserve degraded; UPS output and load require separate checks"),
    "UPS_ON_BATTERY":("UPS-PAR input availability 0; transfer to battery indicated",
                      "Loss of input supply; downstream service availability unconfirmed"),
    "PDU_OUTLET_FAILURE":("PDU-PAR outlet load 0 W versus 310 W reference",
                          "Outlet power anomaly; alternate feed and host status require verification"),
    "PSU_REDUNDANCY_LOSS":("PSU-PAR healthy power supplies 1/2",
                           "Redundancy degraded; host availability requires an independent heartbeat"),
    "SITE_POWER_LOSS":("SITEPOWER-PAR supply availability 0",
                       "Site supply interruption; UPS reserve and service impact unconfirmed"),
    "COOLING_FAILURE":("COOLING-PAR rack inlet temperature 39 C versus 24 C reference",
                       "Thermal excursion; cooling and host health require separate checks"),
}
BY_ID={r[0]:r for r in SCENARIOS}
ASSET_TYPES={P+r[0]:r[1] for r in ASSETS}
ASSET_TYPES.update({P+"LB-PAR":"load_balancer",P+"FW-PAR":"firewall"})

def validate_metadata(meta,kind,scope):
    return validate(meta,kind,scope,version=VERSION,by_id=BY_ID)

def batch(scenario_id,tick,at):
    records=generate(scenario_id,tick,at,version=VERSION,by_id=BY_ID,source=SOURCE,prefix=PREFIX)
    if scenario_id in FACILITIES_MESSAGES:
        messages=dict(zip(("log","event"),FACILITIES_MESSAGES[scenario_id]))
        for row in records:
            if row["kind"] in messages:
                row["enterprise"]["message"]=messages[row["kind"]]
    return records

def definitions():
    rows=[]
    for ident,asset,category,metric,unit,nominal,abnormal,_,diagnostic,verification in SCENARIOS:
        incident=get_enterprise_incident(ident)
        if incident["signal"]!=metric:
            raise ValueError("datacenter catalog metric mismatch")
        rows.append({"scenario_id":ident,"related_incident_type":ident,"domain":incident["domain"],
            "asset_id":P+asset,"asset_type":ASSET_TYPES[P+asset],"metric":metric,"unit":unit,
            "baseline":nominal,"incident":abnormal,"diagnostic_guidance":diagnostic,
            "verification_criterion":verification,"classification":"MODEL_GENERATED",
            "relationship":"RELATED_NOT_EQUIVALENT","resolution_status":"DOCUMENTED_ONLY",
            "measurement_performed":False,"action_authorized":False,"production_authorized":False,
            "operational_decision":"DENY","worker_submission":None})
    return {"version":VERSION,"items":rows,"inventory_authority":False}

def describe(graph):
    for ident,kind,name,site in ASSETS:
        n=graph.nodes[P+ident]
        if (n["type"],n["name"],n["site"])!=(kind,name,site):
            raise ValueError("datacenter CMDB node mismatch")
    if not {(P+a,P+b,rel) for a,b,rel in EDGES}<=set(graph.edges):
        raise ValueError("datacenter CMDB edge mismatch")
    result=definitions()
    for row in result["items"]:
        root=row["asset_id"]
        if graph.nodes[root]["type"]!=row["asset_type"]:
            raise ValueError("datacenter asset type mismatch")
        row["potential_applications"]=sorted(graph.scope(root)["applications"])
    return {**result,"catalog_sha256":digest(result)}
