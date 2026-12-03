"""Versioned expanded enterprise scenario library; legacy E10 remains unchanged.

All V2 incidents are modeled. Candidate resolutions are documentation only
until individually implemented and qualified by an independent Policy/Worker.
"""
from datetime import datetime,timedelta
from enterprise_context import P,digest,normalize
VERSION="ENTERPRISE_EXPANDED_V2"
ASSETS=[["K8S-PAR","container_platform","Paris Kubernetes cluster","PAR"],["POD-PAY","container","Payments workload","PAR"],["REGISTRY-PAR","registry","OCI registry","PAR"],["DNS-PAR","dns","Enterprise resolver","PAR"],["LB-PAR","load_balancer","Paris application ingress","PAR"],["FW-PAR","firewall","Paris perimeter firewall","PAR"],["TLS-PAY","certificate","Payments TLS certificate","PAR"],["CACHE-PAY","cache","Payments Redis cache","PAR"],["QUEUE-CRM","message_broker","CRM event broker","PAR"],["BACKUP-LYO","backup","Lyon backup service","LYO"],["OBJECT-LYO","object_storage","Lyon object storage","LYO"],["VPN-LYO","vpn","Lyon remote access gateway","LYO"]]
EDGES=[["INFRA-PAR","K8S-PAR","contains"],["INFRA-PAR","POD-PAY","contains"],["INFRA-PAR","REGISTRY-PAR","contains"],["INFRA-PAR","DNS-PAR","contains"],["INFRA-PAR","LB-PAR","contains"],["INFRA-PAR","FW-PAR","contains"],["INFRA-PAR","TLS-PAY","contains"],["INFRA-PAR","CACHE-PAY","contains"],["INFRA-PAR","QUEUE-CRM","contains"],["INFRA-LYO","BACKUP-LYO","contains"],["INFRA-LYO","OBJECT-LYO","contains"],["INFRA-LYO","VPN-LYO","contains"],["POD-PAY","K8S-PAR","requires"],["POD-PAY","REGISTRY-PAR","requires"],["APP-PAY","POD-PAY","requires"],["APP-PAY","LB-PAR","requires"],["APP-PAY","TLS-PAY","requires"],["APP-PAY","CACHE-PAY","requires"],["LB-PAR","DNS-PAR","requires"],["LB-PAR","FW-PAR","requires"],["FW-PAR","NET-PAR","requires"],["APP-CRM","QUEUE-CRM","requires"],["QUEUE-CRM","LINUX-PAR","requires"],["APP-HR","VPN-LYO","requires"],["VPN-LYO","NET-LYO","requires"],["BACKUP-LYO","OBJECT-LYO","requires"],["OBJECT-LYO","STORAGE-LYO","requires"]]
SCENARIOS=[["K8S_CAPACITY","K8S-PAR","capacity","unschedulable_pods","count",0,8,"REBALANCE_LAB_WORKLOAD","Check scheduler events and node capacity","Pending pods return to zero"],["POD_CRASH_LOOP","POD-PAY","availability","restart_count_delta","count",0,12,"RESTART_LAB_CONTAINER","Inspect exit reason and recent deployment","Readiness and restart rate stabilize"],["REGISTRY_PULL_FAILURE","REGISTRY-PAR","dependency","pull_error_rate","percent",0,65,"RESTORE_LAB_IMAGE_REFERENCE","Check image digest and registry reachability","Image pull succeeds"],["DNS_FAILURE","DNS-PAR","connectivity","dns_failure_rate","percent",0,70,"RESET_LAB_DNS_FIXTURE","Compare independent resolver queries","DNS success rate returns to baseline"],["LB_UNHEALTHY","LB-PAR","availability","healthy_backends","count",4,0,"RESTORE_LAB_BACKEND_POOL","Check backend readiness and health probes","Healthy backend count restored"],["FIREWALL_DENIAL","FW-PAR","configuration","blocked_request_rate","percent",1,80,"REVIEW_LAB_RULE_CHANGE","Review authorized rule and dependency scope","Expected allowed flow succeeds"],["TLS_EXPIRY","TLS-PAY","certificate","remaining_validity_days","days",90,0,"RENEW_LAB_CERTIFICATE","Validate chain, expiry and hostname","Certificate validates with future expiry"],["CACHE_EVICTION","CACHE-PAY","performance","eviction_rate","count_per_minute",2,900,"RESET_LAB_CACHE_PRESSURE","Check eviction rate and memory pressure","Evictions and latency return to baseline"],["BROKER_BACKLOG","QUEUE-CRM","performance","consumer_lag","messages",20,12000,"RESUME_LAB_CONSUMER","Check producer rate and consumer health","Consumer lag decreases below threshold"],["BACKUP_FAILURE","BACKUP-LYO","data_protection","failed_backup_jobs","count",0,3,"REVIEW_LAB_BACKUP_RETRY","Check job status and destination capacity","Independent restore check succeeds"],["OBJECT_STORAGE_ERRORS","OBJECT-LYO","availability","request_error_rate","percent",0,55,"RESTORE_LAB_OBJECT_FIXTURE","Check storage availability and error classes","Read/write test succeeds on disposable object"],["VPN_TUNNEL_LOSS","VPN-LYO","connectivity","tunnel_availability","percent",100,0,"RECONNECT_LAB_TUNNEL_FIXTURE","Compare tunnel and local network state","Tunnel health and access probe recover"],["CACHE_CONNECTION_FAILURE","CACHE-PAY","dependency","connection_failure_rate","percent",0,75,"RESTORE_LAB_CACHE_CONNECTION","Check cache connectivity and application fallback","Independent connection probe succeeds"],["BROKER_CONSUMER_FAILURE","QUEUE-CRM","availability","active_consumers","count",4,0,"RESUME_LAB_CONSUMER","Compare consumer health and backlog","Consumer count and lag recover"],["DNS_HIGH_LATENCY","DNS-PAR","performance","resolution_latency_ms","ms",5,400,"RESET_LAB_DNS_FIXTURE","Compare resolver latency with network path","Independent DNS latency recovers"],["POD_MEMORY_PRESSURE","POD-PAY","capacity","memory_utilization","percent",35,98,"REBALANCE_LAB_WORKLOAD","Check resource pressure and restart history","Memory utilization returns to baseline"]]
BY_ID={r[0]:r for r in SCENARIOS}
ASSET_TYPES={P+r[0]:r[1] for r in ASSETS}

def describe(graph):
    for ident,kind,name,site in ASSETS:
        n=graph.nodes[P+ident]
        if (n["type"],n["name"],n["site"])!=(kind,name,site):
            raise ValueError("expanded CMDB node mismatch")
    if not {(P+a,P+b,r) for a,b,r in EDGES}<=set(graph.edges):
        raise ValueError("expanded CMDB incomplete")
    rows=[]
    for ident,asset,category,metric,unit,nominal,abnormal,action,diagnostic,verify in SCENARIOS:
        root=P+asset
        scope=graph.scope(root)
        row={"scenario_id":ident,"incident_type":category,"asset_id":root,"asset_type":ASSET_TYPES[root],
             "metric":metric,"unit":unit,"baseline":nominal,"incident":abnormal,
             "candidate_resolution":action,"resolution_status":"DOCUMENTED_ONLY",
             "diagnostic_guidance":diagnostic,"verification_criterion":verify,
             "potential_applications":sorted(scope["applications"]),"classification":"MODEL_GENERATED",
             "production_authorized":False,"action_authorized":False,"operational_decision":"DENY"}
        rows.append(row)
    result={"classification":"SYNTHETIC_EXPANDED_ENTERPRISE_CATALOG","version":VERSION,
            "asset_count":len(ASSETS),"relationship_count":len(EDGES),"scenarios":rows,
            "production_authorized":False,"operational_decision":"DENY"}
    return {**result,"catalog_sha256":digest(result)}

def validate_metadata(meta,kind,scope,*,version=VERSION,by_id=BY_ID):
    if (type(meta) is not dict or set(meta)!={"classification","campaign","scenario_id","tick","metric","unit","phase","value"}
        or meta["classification"]!="MODEL_GENERATED" or meta["campaign"]!=version
        or type(meta["tick"]) is not int or not 1<=meta["tick"]<=10000):
        raise ValueError("invalid expanded scenario")
    ident=meta["scenario_id"]
    if type(ident) is not str or ident not in by_id:
        raise ValueError("unknown expanded scenario")
    row=by_id[ident]
    if (scope["asset_id"]!=P+row[1] or any(k in scope for k in ("application_id","group_id","user_id"))
            or meta["metric"]!=row[3] or meta["unit"]!=row[4]):
        raise ValueError("expanded scope mismatch")
    if kind=="metric":
        if meta["phase"] not in ("baseline","incident") or type(meta["value"]) not in (int,float) or meta["value"]!=row[5 if meta["phase"]=="baseline" else 6]:
            raise ValueError("modeled value mismatch")
    elif kind not in ("log","event") or meta["phase"]!=kind or meta["value"] is not None:
        raise ValueError("modeled phase mismatch")
    return row

def batch(scenario_id,tick,at,*,version=VERSION,by_id=BY_ID,source="expanded-enterprise-v2",prefix="expanded-v2"):
    if type(scenario_id) is not str or scenario_id not in by_id:
        raise ValueError("unknown expanded scenario")
    if type(tick) is not int or not 1<=tick<=10000:
        raise ValueError("invalid expanded tick")
    row=by_id[scenario_id]
    ident,asset,category,metric,unit,nominal,abnormal,action,diagnostic,verify=row
    stamp=datetime.strptime(at,"%Y-%m-%dT%H:%M:%SZ")
    records=[]
    for kind,phase,value,offset in (("metric","baseline",nominal,-30),("metric","incident",abnormal,0),("log","log",None,1),("event","event",None,2)):
        scope={"asset_id":P+asset,"occurred_at":(stamp+timedelta(seconds=offset)).strftime("%Y-%m-%dT%H:%M:%SZ"),
               "scenario":{"classification":"MODEL_GENERATED","campaign":version,"scenario_id":ident,"tick":tick,
                            "metric":metric,"unit":unit,"phase":phase,"value":value}}
        if kind!="metric":scope["message"]="Modeled "+ident+" "+kind
        normalize(scope,kind)
        records.append({"id":f"{prefix}-{tick}-{ident.lower()}-{phase}","kind":kind,"source":source,
                        "resource":P+asset,"tenant":"synthetic-demo","synthetic":True,"severity":"critical","enterprise":scope})
    return records
