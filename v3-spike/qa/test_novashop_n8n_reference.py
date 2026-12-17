"""Synthetic contract tests only; no real GLPI or n8n claim."""
import copy
import json
import unittest
from novashop_n8n_gateway import load,resolve
class ReferenceTests(unittest.TestCase):
    def fixture(self):
        tickets=[]
        for i,s in enumerate(("DOWN","LATENCY","MEDIA_MISSING"),1):
            rid=f"RUN-{i:016X}"
            tickets.append({"title":"[SYNTHETIC] "+rid,"status":"OPEN","ticket_id":i,
                            "content_sha256":"a"*64,"binding":{"run":rid,"scenario":"NOVASHOP_S3_"+s,
                            "incident":"INC-CI-INGEST-"+f"{i:032x}","evidence":"EVD-"+str(i),
                            "evidence_sha256":"b"*64,"case_sha256":"c"*64}})
        return {"classification":"NOVASHOP_GLPI_HISTORICAL_LAB_HANDOFF","source_sha":"a"*40,
                "readback_sha256":"d"*64,"tickets":tickets,"ticket_inventory_ids":[1,2,3,4],
                "action_authorized":False,"production_authorized":False,"operational_decision":"DENY","root_cause":"UNKNOWN"}
    def test_reference_repeat(self):
        by=load(json.dumps(self.fixture()).encode())
        rid=next(iter(by))
        raw=json.dumps({"run_id":rid,"synthetic":True,"tenant":"synthetic-demo"}).encode()
        self.assertEqual(resolve(raw,by),resolve(raw,by))
        self.assertIs(resolve(raw,by)["execution_submitted"],False)
    def test_refuse_mutations(self):
        for mutation in (lambda d:d.update(production_authorized=True),lambda d:d["tickets"][1].update(ticket_id=1),
                         lambda d:d.update(ticket_inventory_ids=[1,2]),lambda d:d["tickets"][0]["binding"].update(scenario="PROD"),
                         lambda d:d["tickets"][0].update(status="CLOSED")):
            d=self.fixture();mutation(d)
            with self.assertRaises(ValueError):load(json.dumps(d).encode())
        by=load(json.dumps(self.fixture()).encode())
        for data in ({"run_id":"RUN-FFFFFFFFFFFFFFFF","synthetic":True,"tenant":"synthetic-demo"},
                     {"run_id":next(iter(by)),"synthetic":False,"tenant":"synthetic-demo"},
                     {"run_id":next(iter(by)),"synthetic":True,"tenant":"synthetic-demo","execute":True}):
            with self.assertRaises(ValueError):resolve(json.dumps(data).encode(),by)
        with self.assertRaises(ValueError):resolve(b'{"run_id":"x","run_id":"y","synthetic":true,"tenant":"synthetic-demo"}',by)
if __name__=="__main__":unittest.main()
