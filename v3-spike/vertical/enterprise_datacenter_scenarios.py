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
BY_ID={r[0]:r for r in SCENARIOS}
ASSET_TYPES={P+r[0]:r[1] for r in ASSETS}
ASSET_TYPES.update({P+"LB-PAR":"load_balancer",P+"FW-PAR":"firewall"})

def validate_metadata(meta,kind,scope):
    return validate(meta,kind,scope,version=VERSION,by_id=BY_ID)

def batch(scenario_id,tick,at):
    return generate(scenario_id,tick,at,version=VERSION,by_id=BY_ID,source=SOURCE,prefix=PREFIX)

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
