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

def fixture():
    now=1767225600
    observation=collect("NOVASHOP_S3_DOWN",reader=lambda p,e,t: now-1 if e.startswith("min(timestamp") else 0.0,clock=lambda:now)
    incident,=ingest(records(observation))["incidents"]
    iid="INC-CI-INGEST-"+hashlib.sha256(json.dumps(incident,sort_keys=True,separators=(",",":")).encode()).hexdigest()[:32]
    payload={"run_id":RID,"incident_id":iid,"resource":incident["resource"],
             "correlation_id":incident["id"],"signal":incident["evidence"][0]}
    item={"evidence_id":"EVD-"+"C"*16,"payload_hash":hashlib.sha256(json.dumps(payload,sort_keys=True,separators=(",",":")).encode()).hexdigest(),
          "source":"v3-synthetic-ingestion","provenance":{"run_id":RID,"synthetic":True},"payload":payload}
    graph=topology()
    impact={"root":"NODE-CI-NOVASHOP-S3","affected":[{"node_id":"NODE-CI-NOVASHOP-"+n,"depth":0 if n=="S3" else 1} for n in ("S3","IMAGES","TEXTS","VIDEOS")]}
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
