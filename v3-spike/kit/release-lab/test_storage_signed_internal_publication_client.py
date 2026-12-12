from unittest import TestCase
from storage_signed_internal_publication_client import route
class Tests(TestCase):
    def test_fixed_reads(self):
        self.assertEqual(route(18141,"/api/noc/runs/RUN-"+"A"*16+"/storage-selection",None),("core",810,"GET"))
        self.assertEqual(route(18142,"/api/evidence/EVD-"+"A"*16,None),("evidence",812,"GET"))
    def test_fixed_run(self):
        d={"mode":"DEMO","scenario_id":"SAN_REPLICATION_LAG","incident_id":"INC-CI-STORAGE","idempotency_key":"ci-storage-native:"+"a"*32}
        self.assertEqual(route(18141,"/api/runs",d),("core",810,"POST"))
        for k,v in (("mode","LIVE"),("scenario_id","HTTP"),("idempotency_key","foreign")):
            with self.assertRaises(ValueError):route(18141,"/api/runs",{**d,k:v})
    def test_refuse_other_routes(self):
        for port,path,doc in ((18141,"/api/runs/RUN-"+"A"*16+"/gates",{}),(18142,"/api/evidence",{}),(18143,"/api/twin/synthetic-event",{}),(18141,"/health",None),(18142,"/api/evidence/../health",None)):
            with self.assertRaises(ValueError):route(port,path,doc)
