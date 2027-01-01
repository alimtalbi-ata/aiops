import copy
import hashlib
import json
import unittest
from unittest.mock import patch

from ingestion_demo import ingest
from lab_context import dynamic_context
from novashop_context import bind, verify_impact
from novashop_lab import collect, records, topology

RID = "RUN-" + "A"*16

def fixture(scenario="NOVASHOP_S3_DOWN", rid=RID):
    now=1767225600
    observation=collect(scenario,reader=lambda p,e,t: now-1 if e.startswith("min(timestamp") else (1.0 if scenario=="NOVASHOP_API_LOSS" else 0.8 if scenario=="NOVASHOP_S3_LATENCY" else 55.0 if scenario=="NOVASHOP_HIGH_LOAD" else 0.0),clock=lambda:now)
    incident,=ingest(records(observation))["incidents"]
    iid="INC-CI-INGEST-"+hashlib.sha256(json.dumps(incident,sort_keys=True,separators=(",",":")).encode()).hexdigest()[:32]
    payload={"run_id":rid,"incident_id":iid,"resource":incident["resource"],
             "correlation_id":incident["id"],"signal":incident["evidence"][0]}
    item={"evidence_id":"EVD-"+"C"*16,"payload_hash":hashlib.sha256(json.dumps(payload,sort_keys=True,separators=(",",":")).encode()).hexdigest(),
          "source":"v3-synthetic-ingestion","provenance":{"run_id":rid,"synthetic":True},"payload":payload}
    graph=topology()
    root, targets = {"NOVASHOP_S3_DOWN":("S3",["IMAGES","TEXTS","VIDEOS"]),"NOVASHOP_S3_LATENCY":("S3",["IMAGES","TEXTS","VIDEOS"]),
                     "NOVASHOP_REDIS_DOWN":("REDIS",["CATALOG"]),
                     "NOVASHOP_POSTGRES_DOWN":("POSTGRES",["CATALOG","ORDERS"]),
                     "NOVASHOP_GATEWAY_DOWN":("NGINX",["CATALOG","ORDERS","IMAGES","TEXTS","VIDEOS"]),
                     "NOVASHOP_API_LOSS":("API",["CATALOG","ORDERS","IMAGES","TEXTS","VIDEOS"]),
                     "NOVASHOP_HIGH_LOAD":("API",["CATALOG","ORDERS","IMAGES","TEXTS","VIDEOS"])}[scenario]
    impact={"root":"NODE-CI-NOVASHOP-"+root,"affected":[{"node_id":"NODE-CI-NOVASHOP-"+n,"depth":0 if n==root else 1} for n in [root,*targets]]}
    return item,graph,impact

class NovaContextTests(unittest.TestCase):
    def test_exact_binding_and_topology(self):
        item,graph,impact=fixture()
        link,observation=bind([item],graph)
        self.assertEqual(observation["value"],0.0)
        self.assertEqual(observation["threshold"],1)
        verify_impact(link,impact["affected"])
        self.assertNotIn("NODE-CI-NOVASHOP-ORDERS",{x["node_id"] for x in link["potential_capabilities"]})
        for rows,g in (([item,item],graph),([item],dict(graph,edges=graph["edges"][:-1]))):
            with self.assertRaises(ValueError): bind(rows,g)
        tampered=copy.deepcopy(item)
        tampered["payload"]["signal"]["enterprise"]["message"]=tampered["payload"]["signal"]["enterprise"]["message"].replace('"value":0.0','"value":1.0')
        with self.assertRaises(ValueError): bind([tampered],graph)
        with self.assertRaises(ValueError): verify_impact(link,impact["affected"]+[{"node_id":"NODE-CI-NOVASHOP-ORDERS","depth":1}])

    def test_redis_and_postgres_have_distinct_impact_and_evidence(self):
        redis,graph,redis_impact=fixture("NOVASHOP_REDIS_DOWN","RUN-"+"B"*16)
        pg,_,pg_impact=fixture("NOVASHOP_POSTGRES_DOWN","RUN-"+"D"*16)
        r,ro=bind([redis],graph)
        p,po=bind([pg],graph)
        self.assertEqual(ro["resource"],"novashop-redis")
        self.assertEqual(po["resource"],"novashop-postgres")
        self.assertNotEqual(redis["payload_hash"],pg["payload_hash"])
        verify_impact(r,redis_impact["affected"])
        verify_impact(p,pg_impact["affected"])
        self.assertEqual([x["node_id"] for x in r["potential_capabilities"]],["NODE-CI-NOVASHOP-CATALOG"])
        self.assertIn("NODE-CI-NOVASHOP-ORDERS",{x["node_id"] for x in p["potential_capabilities"]})
        with self.assertRaises(ValueError): verify_impact(r,pg_impact["affected"])
        foreign=copy.deepcopy(redis);foreign["payload"]["incident_id"]=pg["payload"]["incident_id"]
        with self.assertRaises(ValueError): bind([foreign],graph)

    def test_gateway_has_five_capabilities_and_no_backend_fault_inference(self):
        item,graph,impact=fixture("NOVASHOP_GATEWAY_DOWN")
        link,observation=bind([item],graph)
        self.assertEqual(observation["resource"],"novashop-nginx")
        self.assertEqual(len(link["potential_capabilities"]),5)
        self.assertFalse(link["causality_established"])
        verify_impact(link,impact["affected"])
        with self.assertRaises(ValueError):
            verify_impact(link,impact["affected"]+[{"node_id":"NODE-CI-NOVASHOP-POSTGRES","depth":1}])

    def test_partial_api_loss_keeps_distinct_replica_metric(self):
        item,graph,impact=fixture("NOVASHOP_API_LOSS")
        link,observation=bind([item],graph)
        self.assertEqual((observation["resource"],observation["value"],observation["threshold"],observation["unit"]),
                         ("novashop-api",1.0,2,"replicas"))
        self.assertEqual(len(link["potential_capabilities"]),5)
        self.assertFalse(link["causality_established"])
        verify_impact(link,impact["affected"])
        with self.assertRaises(ValueError):
            verify_impact(link,impact["affected"]+[{"node_id":"NODE-CI-NOVASHOP-NGINX","depth":1}])

    def test_s3_latency_distinct_from_unavailability(self):
        slow,graph,impact=fixture("NOVASHOP_S3_LATENCY")
        down,_,_=fixture("NOVASHOP_S3_DOWN")
        link,observation=bind([slow],graph)
        self.assertEqual((observation["resource"],observation["value"],observation["threshold"],observation["unit"]),
                         ("novashop-s3",0.8,0.5,"seconds"))
        self.assertNotEqual(slow["payload_hash"],down["payload_hash"])
        verify_impact(link,impact["affected"])
        self.assertFalse(link["causality_established"])

    def test_high_load_preserves_request_rate_not_outage(self):
        item,graph,impact=fixture("NOVASHOP_HIGH_LOAD")
        link,observation=bind([item],graph)
        self.assertEqual((observation["resource"],observation["value"],observation["threshold"],observation["unit"]),
                         ("novashop-api",55.0,40,"requests/s"))
        self.assertFalse(link["causality_established"])
        verify_impact(link,impact["affected"])

    def test_only_read_route_can_opt_in_and_hash_is_verified(self):
        item,graph,impact=fixture()
        core={"run":{"mode":"DEMO","run_id":RID,"incident_id":item["payload"]["incident_id"]}}
        def get(port,path):
            return graph if path.endswith("/graph") else impact if "/impact/" in path else {"items":[item]}
        with patch("core_read.read_run",return_value=core),patch("lab_context.get",side_effect=get):
            with self.assertRaisesRegex(ValueError,"unknown enterprise root"):
                dynamic_context(8001,"token",RID,8002,8003,"NODE-CI-ROOT",multiasset=True)
            _,details=dynamic_context(8001,"token",RID,8002,8003,"NODE-CI-ROOT",multiasset=True,allow_novashop=True)
            self.assertEqual(details["root"],"NODE-CI-NOVASHOP-S3")
            self.assertEqual(details["policy"],"DENY")
            self.assertEqual(details["novashop_observation"]["payload_hash"],item["payload_hash"])
            item["payload_hash"]="f"*64
            with self.assertRaisesRegex(ValueError,"hash mismatch"):
                dynamic_context(8001,"token",RID,8002,8003,"NODE-CI-ROOT",multiasset=True,allow_novashop=True)

if __name__=="__main__": unittest.main()
