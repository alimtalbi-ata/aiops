"""NovaShop LAB Prometheus observations -> existing Core/Evidence ingestion.

Read-only collector. Never injects a fault, grants permission or executes Docker.
The synthetic tenant describes the workload; observations are fetched from Prometheus.
"""
import argparse
import hashlib
import json
import math
import os
import time
from datetime import datetime, timezone
from urllib.parse import urlencode
from urllib.request import build_opener, HTTPRedirectHandler, ProxyHandler

RPS='sum(rate(shop_http_requests_total{job="shop-api",route=~"/api/catalog|/api/orders"}[1m]))'
P95='histogram_quantile(0.95,sum by(le)(rate(shop_http_duration_seconds_bucket{job="shop-api",route=~"/api/catalog|/api/orders"}[1m])))'
ERRORS='sum(rate(shop_http_requests_total{job="shop-api",route=~"/api/catalog|/api/orders",status=~"5.."}[1m]))'
READY='sum(probe_success{job="shop-api-health"})'
DB='min(shop_dependency_up{job="shop-api",dependency="postgres"})'
CACHE='min(shop_dependency_up{job="shop-api",dependency="redis"})'
PROBE='min(probe_success{job="gateway-probe"})'
API_RAW='probe_success{job="shop-api-health"}'
HTTP_RAW='shop_http_requests_total{job="shop-api",route=~"/api/catalog|/api/orders"}'
LAT_RAW='shop_http_duration_seconds_count{job="shop-api",route=~"/api/catalog|/api/orders"}'
DB_RAW='shop_dependency_up{job="shop-api",dependency="postgres"}'
CACHE_RAW='shop_dependency_up{job="shop-api",dependency="redis"}'
PROBE_RAW='probe_success{job="gateway-probe"}'

S3_RAW='shop_dependency_up{job="shop-api",dependency="s3"}'
S3_LAT_RAW='shop_dependency_probe_seconds{job="shop-api",dependency="s3"}'
MEDIA_STATUS_RAW='probe_http_status_code{job="media-probe"}'

# Canonical incident families are references, not executable command IDs.
SCENARIOS={
    "NOVASHOP_API_LOSS": ("DEPENDENCY_UNAVAILABLE","api",READY,API_RAW,"lt",2,"replicas","Swarm task replacement; check new task ID"),
    "NOVASHOP_LATENCY": ("HTTP_LATENCY","api",P95,LAT_RAW,"gt",0.5,"seconds","Isolate slow task; verify fresh latency"),
    "NOVASHOP_HTTP_5XX": ("DEPENDENCY_UNAVAILABLE","api",ERRORS,HTTP_RAW,"gt",0.1,"errors/s","Compare per-task errors; replace only verified unhealthy task"),
    "NOVASHOP_HIGH_LOAD": ("HTTP_LATENCY","api",RPS,HTTP_RAW,"gt",40,"requests/s","Assess healthy replica count and DB before scaling"),
    "NOVASHOP_REDIS_DOWN": ("DEPENDENCY_UNAVAILABLE","redis",CACHE,CACHE_RAW,"lt",1,"boolean","Check cache fallback and restore dependency"),
    "NOVASHOP_POSTGRES_DOWN": ("DEPENDENCY_UNAVAILABLE","postgres",DB,DB_RAW,"lt",1,"boolean","Restore database; do not scale into dependency outage"),
    "NOVASHOP_S3_DOWN": ("DEPENDENCY_UNAVAILABLE","s3","min("+S3_RAW+")",S3_RAW,"lt",1,"boolean","Check S3 independently; keep orders available"),
    "NOVASHOP_S3_LATENCY": ("HTTP_LATENCY","s3","max("+S3_LAT_RAW+")",S3_LAT_RAW,"gt",0.5,"seconds","Compare object storage probe latency and availability; do not scale API blindly"),
    "NOVASHOP_S3_MEDIA_MISSING": ("OBJECT_API_ERRORS","s3","max("+MEDIA_STATUS_RAW+" == bool 404)",MEDIA_STATUS_RAW,"gt",0,"boolean","Confirm HTTP 404 and object identity; distinguish missing object from S3 outage"),
    "NOVASHOP_GATEWAY_DOWN": ("DEPENDENCY_UNAVAILABLE","nginx",PROBE,PROBE_RAW,"lt",1,"boolean","Verify gateway and upstream separately"),
}

# Optional isolated LAB topology. Provider -> capability matches the
# existing Twin forward impact traversal, separate from legacy enterprise Graph.
TWIN_PREFIX="NODE-CI-NOVASHOP-"
TWIN_NODES=[["NGINX","load_balancer","NovaShop Nginx"],["API","container_platform","NovaShop API replicas"],["POSTGRES","database","NovaShop PostgreSQL"],["REDIS","cache","NovaShop Redis"],["S3","object_storage","NovaShop SeaweedFS S3"],["CATALOG","application","NovaShop catalogue"],["ORDERS","application","NovaShop commandes"],["IMAGES","application","NovaShop images"],["TEXTS","application","NovaShop descriptions"],["VIDEOS","application","NovaShop videos"]]
TWIN_EDGES=[["NGINX","CATALOG","supports"],["NGINX","ORDERS","supports"],["NGINX","IMAGES","supports"],["NGINX","TEXTS","supports"],["NGINX","VIDEOS","supports"],["API","CATALOG","supports"],["API","ORDERS","supports"],["API","IMAGES","supports"],["API","TEXTS","supports"],["API","VIDEOS","supports"],["POSTGRES","CATALOG","supports"],["POSTGRES","ORDERS","supports"],["REDIS","CATALOG","accelerates"],["S3","IMAGES","supports"],["S3","TEXTS","supports"],["S3","VIDEOS","supports"]]

def topology():
    return {"classification":"NOVASHOP_LAB_MODELED_TOPOLOGY","site":"NOVASHOP-LAB",
            "nodes":[{"node_id":TWIN_PREFIX+key,"type":kind,"name":name,"site":"NOVASHOP-LAB"}
                     for key,kind,name in TWIN_NODES],
            "edges":[{"edge_id":f"EDGE-CI-NOVASHOP-{i:02}","source_id":TWIN_PREFIX+root,
                      "target_id":TWIN_PREFIX+cap,"relation_type":relation}
                     for i,(root,cap,relation) in enumerate(TWIN_EDGES,1)],
            "inventory_authority":False,"observed_outage_established":False,
            "action_authorized":False,"production_authorized":False}

def topology_impact(scenario_id):
    family,target,*_=SCENARIOS[scenario_id]
    root=target.upper()
    return {"scenario_id":scenario_id,"incident_type":family,"resource":"novashop-"+target,
            "evidence_asset_id":"NODE-CI-ENT-NOVASHOP-"+root,"twin_root":TWIN_PREFIX+root,
            "potential_capabilities":[{"node_id":TWIN_PREFIX+cap,"relation_type":relation}
                                      for provider,cap,relation in TWIN_EDGES if provider==root],
            "classification":"POTENTIAL_EXPOSURE_ONLY","observed_outage_established":False,
            "causality_established":False,"action_authorized":False,"production_authorized":False}

def verify_topology(graph):
    expected=topology()
    ids={row["node_id"] for row in expected["nodes"]}
    def index(rows,key,fields):
        result={}
        for row in rows:
            identity=row[key]
            if identity in result: raise ValueError("duplicate NovaShop identity")
            result[identity]={field:row[field] for field in fields}
        return result
    nodes=[row for row in graph["nodes"] if row["node_id"].startswith(TWIN_PREFIX)]
    edges=[row for row in graph["edges"] if row["source_id"].startswith(TWIN_PREFIX) or row["target_id"].startswith(TWIN_PREFIX) or row["edge_id"].startswith("EDGE-CI-NOVASHOP-")]
    nf=("node_id","type","name","site")
    ef=("edge_id","source_id","target_id","relation_type")
    if (index(nodes,"node_id",nf)!=index(expected["nodes"],"node_id",nf)
        or index(edges,"edge_id",ef)!=index(expected["edges"],"edge_id",ef)
        or any(row["source_id"] not in ids or row["target_id"] not in ids for row in edges)):
        raise ValueError("NovaShop Twin topology mismatch")
    return expected

def catalog():
    return [{"scenario_id":key,"incident_type":row[0],"resource":"novashop-"+row[1],
             "promql":row[2],"comparison":row[4],"threshold":row[5],"unit":row[6],
             "diagnostic_guidance":row[7],"classification":"LAB_SCENARIO_DEFINITION",
             "runtime_qualification_attested":False,"action_authorized":False,
             "production_authorized":False,"operational_decision":"DENY"}
            for key,row in sorted(SCENARIOS.items())]

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        raise ValueError("redirect refused")

def query(port,expr,at):
    if type(port) is not int or not 1024<=port<=65535:
        raise ValueError("invalid LAB Prometheus port")
    url="http://127.0.0.1:"+str(port)+"/api/v1/query?"+urlencode({"query":expr,"time":at})
    with build_opener(ProxyHandler({}),NoRedirect()).open(url,timeout=4) as response:
        raw=response.read(65537)
    if len(raw)>65536:
        raise ValueError("oversized response")
    data=json.loads(raw)
    if data.get("status")!="success" or data["data"]["resultType"]!="vector":
        raise ValueError("invalid Prometheus result")
    results=data["data"]["result"]
    if len(results)!=1:
        raise ValueError("metric absent or ambiguous")
    stamp,value=map(float,results[0]["value"])
    if not math.isfinite(stamp) or not math.isfinite(value) or abs(stamp-at)>1:
        raise ValueError("invalid instant sample")
    return value

def collect(scenario_id,port=9090,*,reader=query,clock=time.time,expected_replicas=2):
    if type(expected_replicas) is not int or not 2<=expected_replicas<=8:
        raise ValueError("expected replicas outside LAB bounds")
    family,target,expr,raw,op,threshold,unit,_=SCENARIOS[scenario_id]
    if scenario_id=="NOVASHOP_API_LOSS":
        threshold=expected_replicas
    at=int(clock())
    observed=reader(port,expr,at)
    oldest=reader(port,"min(timestamp("+raw+"))",at)
    now=clock()
    if not all(type(v) in (float,int) and math.isfinite(v) for v in (observed,oldest,now)) or observed<0 or not 0<=at-oldest<=20 or not 0<=now-at<=20 or not 0<=now-oldest<=20:
        raise ValueError("stale or invalid LAB metric")
    if unit=="boolean" and observed not in (0,1):
        raise ValueError("invalid boolean metric")
    if unit=="replicas" and (observed!=int(observed) or observed>8):
        raise ValueError("invalid replica count")
    triggered=observed<threshold if op=="lt" else observed>threshold
    snapshot={"scenario_id":scenario_id,"incident_type":family,"resource":"novashop-"+target,
              "value":observed,"unit":unit,"threshold":threshold,"comparison":op,
              "observed_at":at,"oldest_sample_at":oldest,"triggered":triggered,
              "classification":"PROMETHEUS_LAB_OBSERVATION","production_authorized":False}
    return snapshot

def records(snapshot):
    """The existing ingestion contract supports bounded event messages, not arbitrary KPI types.
    Preserve the actual value/unit in the event; never pretend a P95 is a five-probe median.
    """
    if snapshot.get("triggered") is not True:
        raise ValueError("no incident threshold crossed")
    scenario=snapshot["scenario_id"]
    family,target,_,_,op,threshold,unit,_=SCENARIOS[scenario]
    actual=snapshot["threshold"]
    value=snapshot["value"]
    if (snapshot["resource"]!="novashop-"+target or snapshot["incident_type"]!=family
            or snapshot.get("classification")!="PROMETHEUS_LAB_OBSERVATION"
            or snapshot.get("production_authorized") is not False
            or snapshot["unit"]!=unit or snapshot["comparison"]!=op
            or type(actual) not in (int,float) or not math.isfinite(actual)
            or type(value) not in (int,float) or not math.isfinite(value) or value<0
            or (scenario=="NOVASHOP_API_LOSS" and (type(actual) is not int or not 2<=actual<=8 or value!=int(value) or value>8))
            or (scenario!="NOVASHOP_API_LOSS" and actual!=threshold)
            or (unit=="boolean" and value not in (0,1))
            or not (value<actual if op=="lt" else value>actual)
            or type(snapshot["observed_at"]) is not int
            or type(snapshot["oldest_sample_at"]) not in (int,float)
            or not 0<=snapshot["observed_at"]-snapshot["oldest_sample_at"]<=20):
        raise ValueError("invalid or foreign scenario binding")
    message=json.dumps({k:snapshot[k] for k in ("scenario_id","value","unit","threshold","comparison","oldest_sample_at")},sort_keys=True,separators=(",",":"))
    at=datetime.fromtimestamp(snapshot["observed_at"],timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    key=hashlib.sha256((at+message).encode()).hexdigest()[:32]
    return [{"id":"novashop-"+key,"kind":"event","source":"novashop-prometheus-lab",
             "resource":snapshot["resource"],"tenant":"synthetic-demo","synthetic":True,
             "severity":"critical" if scenario in ("NOVASHOP_POSTGRES_DOWN","NOVASHOP_GATEWAY_DOWN") else "warning",
             "enterprise":{"asset_id":"NODE-CI-ENT-NOVASHOP-"+target.upper(),"occurred_at":at,
                           "message":message}}]

def fresh_records(snapshot, *, clock=time.time):
    """Validate the original sample age at the live publication boundary.

    Historical records() remains deterministic for readback and replay audit;
    it does not confer authority to publish an archived observation.
    """
    batch=records(snapshot)
    now=clock()
    if (type(now) not in (int,float) or not math.isfinite(now)
            or not 0<=now-snapshot["observed_at"]<=20
            or not 0<=now-snapshot["oldest_sample_at"]<=20):
        raise ValueError("stale or future LAB publication")
    return batch

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario",choices=sorted(SCENARIOS))
    parser.add_argument("--prometheus-port",type=int,default=9090)
    parser.add_argument("--expected-replicas",type=int,default=2)
    parser.add_argument("--publish",action="store_true")
    parser.add_argument("--core-port",type=int)
    parser.add_argument("--evidence-port",type=int)
    args=parser.parse_args()
    snapshot=collect(args.scenario,args.prometheus_port,expected_replicas=args.expected_replicas)
    output={"observation":snapshot,"action_authorized":False,"production_authorized":False}
    if snapshot["triggered"]:
        from ingestion_demo import ingest
        batch=records(snapshot)
        output["correlation"]=ingest(batch)
        if args.publish:
            if args.core_port is None or args.evidence_port is None or not os.environ.get("AIOPS_CORE_TOKEN"):
                parser.error("publish requires LAB ports and AIOPS_CORE_TOKEN")
            from core_ingest import create_and_persist
            output["publication"]=create_and_persist(fresh_records(snapshot),args.core_port,os.environ["AIOPS_CORE_TOKEN"],args.evidence_port)
    print(json.dumps(output,indent=2,sort_keys=True))

if __name__=="__main__":
    main()
