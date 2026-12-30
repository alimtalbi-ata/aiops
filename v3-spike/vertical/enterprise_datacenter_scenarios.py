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
# Independent, opt-in storage scenarios. The original E14 roster stays frozen.
STORAGE_ASSETS=[
    ["SANVOL-PAR","san_volume","Paris payment SAN volume","PAR"],
    ["SANCTRL-PAR","san_controller","Paris SAN controller","PAR"],
    ["SANFABRIC-PAR","san_fabric","Paris Fibre Channel fabric","PAR"],
    ["NASNODE-LYO","nas_node","Lyon NAS node","LYO"],
    ["NASVOL-LYO","nas_volume","Lyon HR NAS volume","LYO"],
    ["OBJENDPOINT-LYO","object_endpoint","Lyon S3 API endpoint","LYO"],
    ["OBJBUCKET-LYO","object_bucket","Lyon HR object bucket","LYO"],
]
STORAGE_EDGES=[
    *[["INFRA-"+row[3],row[0],"contains"] for row in STORAGE_ASSETS],
    ["SAN-PAR","SANVOL-PAR","requires"],
    ["SAN-PAR","SANCTRL-PAR","requires"],
    ["SAN-PAR","SANFABRIC-PAR","requires"],
    ["NAS-LYO","NASNODE-LYO","requires"],
    ["NAS-LYO","NASVOL-LYO","requires"],
    ["APP-HR","OBJBUCKET-LYO","requires"],
    ["OBJBUCKET-LYO","OBJENDPOINT-LYO","requires"],
    ["OBJBUCKET-LYO","OBJPOOL-LYO","requires"],
]
STORAGE_SCENARIOS=[
    ["SAN_LATENCY","SANVOL-PAR","storage","io_latency_ms","ms",2,125,None,
     "Compare host I/O latency, fabric counters and array queue depth; locate the bottleneck",
     "Independent host I/O latency and throughput within baseline"],
    ["SAN_CAPACITY","SANVOL-PAR","capacity","free_bytes","bytes",2147483648,0,None,
     "Compare volume free space, thin provisioning and snapshot consumption; verify write impact independently",
     "Fresh volume capacity and scoped write probe healthy"],
    ["SAN_CONTROLLER_DOWN","SANCTRL-PAR","availability","health_status","binary",1,0,None,
     "Compare controller heartbeat, failover state and remaining path health; do not infer total array loss",
     "Controller and failover/path health independently verified"],
    ["SAN_REPLICATION_LAG","SANVOL-PAR","replication","replication_lag_seconds","seconds",10,900,None,
     "Compare replication backlog and target connectivity with the configured RPO",
     "Current replication lag within policy and target consistency independently verified"],
    ["SAN_FABRIC_FAULT","SANFABRIC-PAR","connectivity","fc_link_errors","count",0,128,None,
     "Compare FC port CRC and link reset counters with alternate paths and host I/O",
     "Fresh fabric counters and independent multipath probe healthy"],
    ["NAS_PROTOCOL_UNAVAILABLE","NAS-LYO","availability","client_probe_ok","binary",1,0,None,
     "Compare NFS/SMB client probes, name resolution and share export state",
     "Fresh authorized client mount and read/write probe healthy"],
    ["NAS_NODE_FAILURE","NASNODE-LYO","availability","node_health","binary",1,0,None,
     "Check node heartbeat, failover and remaining share endpoints before inferring an outage",
     "Node and independent share probe healthy"],
    ["NAS_LATENCY","NAS-LYO","performance","protocol_latency_ms","ms",4,250,None,
     "Compare client RTT, NAS queue depth and protocol operation latency",
     "Fresh independent client operation latency within baseline"],
    ["NAS_SNAPSHOT_FAILURE","NASVOL-LYO","protection","snapshot_job_state","binary",1,0,None,
     "Inspect snapshot schedule, capacity and job status; distinguish backup failure from share outage",
     "New snapshot job and restore/read probe verified independently"],
    ["OBJECT_API_ERRORS","OBJENDPOINT-LYO","availability","http_5xx_rate","percent",0,30,None,
     "Compare HTTP 5xx, endpoint health and storage backend status; separate error classes",
     "Independent scoped object PUT/GET and HTTP rate healthy"],
    ["OBJECT_REDUNDANCY_LOSS","OBJPOOL-LYO","durability","replica_health","binary",1,0,None,
     "Inspect replica or erasure coding health and repair backlog; do not infer object loss from degraded redundancy",
     "Independent replica health and object integrity check healthy"],
    ["OBJECT_REPLICATION_LAG","OBJBUCKET-LYO","replication","replication_lag_seconds","seconds",5,600,None,
     "Compare bucket replication backlog, target accessibility and RPO",
     "Target object freshness and integrity verified independently"],
    ["OBJECT_AUTH_FAILURE","OBJENDPOINT-LYO","authorization","http_403_rate","percent",0,80,None,
     "Compare scoped credential expiry, policy changes and request identity without exposing secrets",
     "Authorized object probe succeeds and unauthorized probe remains denied"],
]
STORAGE_MESSAGES={
    "SAN_LATENCY":("SANVOL-PAR I/O latency 125 ms versus 2 ms reference","Volume latency excursion; host and array observations require correlation"),
    "SAN_CAPACITY":("SANVOL-PAR free capacity 0 bytes","Volume free-space exhaustion; client write result unconfirmed"),
    "SAN_CONTROLLER_DOWN":("SANCTRL-PAR health indicator 0","Controller unavailable; failover and remaining paths unconfirmed"),
    "SAN_REPLICATION_LAG":("SANVOL-PAR replication lag 900 seconds","Replication backlog elevated; target consistency unverified"),
    "SAN_FABRIC_FAULT":("SANFABRIC-PAR FC link errors 128","Fabric error excursion; alternate path health unconfirmed"),
    "NAS_PROTOCOL_UNAVAILABLE":("NAS-LYO client protocol probe unsuccessful","Client access failure; share node state requires verification"),
    "NAS_NODE_FAILURE":("NASNODE-LYO node health indicator 0","Node unavailable; remaining share access unconfirmed"),
    "NAS_LATENCY":("NAS-LYO protocol latency 250 ms versus 4 ms reference","Client operation latency excursion; root cause unconfirmed"),
    "NAS_SNAPSHOT_FAILURE":("NASVOL-LYO snapshot job state unsuccessful","Snapshot operation failed; share availability and restore integrity unconfirmed"),
    "OBJECT_API_ERRORS":("OBJENDPOINT-LYO HTTP 5xx rate 30 percent","Object endpoint error rate elevated; backend cause unconfirmed"),
    "OBJECT_REDUNDANCY_LOSS":("OBJPOOL-LYO replica health indicator 0","Redundancy degraded; object loss not established"),
    "OBJECT_REPLICATION_LAG":("OBJBUCKET-LYO replication lag 600 seconds","Bucket replica freshness degraded; target consistency unconfirmed"),
    "OBJECT_AUTH_FAILURE":("OBJENDPOINT-LYO HTTP 403 rate 80 percent","Authorization error rate elevated; credential or policy cause unconfirmed"),
}
ASSETS+=STORAGE_ASSETS
EDGES+=STORAGE_EDGES
SCENARIOS+=STORAGE_SCENARIOS
SCENARIO_MESSAGES={
    **FACILITIES_MESSAGES, **STORAGE_MESSAGES,
    "ESXI_HOST_DOWN": ("host-monitor WARN host=ESXI-PAR heartbeat=missing health=0",
                       "Host health probe failed. Check management connectivity and VM failover separately."),
    "NOVA_COMPUTE_DOWN": ("nova-scheduler WARNING host=NOVA-LYO service=nova-compute state=down",
                          "Compute service unavailable for scheduling. Check running instances independently."),
    "NEUTRON_NETWORK_FAILURE": ("network-probe ERROR network=NEUTRON-LYO packet_loss=100%",
                                "No probe replies. Compare tenant network and physical uplink reachability."),
    "SAN_MULTIPATH_DEGRADED": ("multipathd WARN map=SAN-PAR active_paths=1 expected_paths=4",
                               "Three paths unavailable. Verify I/O on the remaining path before failover."),
    "NAS_QUOTA_EXHAUSTION": ("quota-monitor WARN share=NAS-LYO quota_free_bytes=0 previous=1073741824",
                             "Share quota exhausted. Check user limits and free space on the backing pool."),
    "LB_SATURATION": ("proxy WARN frontend=LB-PAR active_connections=10000 baseline=120",
                      "Connection count elevated. Check admission limits and rejected requests."),
    "FIREWALL_SESSION_FULL": ("session-monitor WARN device=FW-PAR session_utilization_pct=100",
                              "Session table at capacity. Compare session churn and new connection drops."),
    "OBJECT_CAPACITY": ("pool-monitor WARN pool=OBJPOOL-LYO usable_bytes=0 previous=10737418240",
                        "No usable pool capacity reported. Verify placement constraints and write responses."),
}
BY_ID={r[0]:r for r in SCENARIOS}
ASSET_TYPES={P+r[0]:r[1] for r in ASSETS}
ASSET_TYPES.update({P+"LB-PAR":"load_balancer",P+"FW-PAR":"firewall"})

def validate_metadata(meta,kind,scope):
    return validate(meta,kind,scope,version=VERSION,by_id=BY_ID)

def batch(scenario_id,tick,at):
    records=generate(scenario_id,tick,at,version=VERSION,by_id=BY_ID,source=SOURCE,prefix=PREFIX)
    if scenario_id in SCENARIO_MESSAGES:
        messages=dict(zip(("log","event"),SCENARIO_MESSAGES[scenario_id]))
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
