"""Synthetic pre-action binding and rejection tests."""
import copy
import unittest
from novashop_s3_preaction import prepare
from novashop_lab import collect
class PreactionTests(unittest.TestCase):
    def fixture(self):
        a={"service_id":"a"*25,"service_version":1,"replicas":1,"image":"chrislusf/seaweedfs:4.54","volume":"novashop_s3data","spec_sha256":"a"*64}
        b=dict(a,replicas=0,service_version=2,spec_sha256="b"*64)
        sample=lambda name,value:collect(name,reader=lambda p,q,t:995 if q.startswith("min(timestamp(") else value,clock=lambda:1000)
        media=[{"key":"products/1/"+x,"status":503} for x in ("image.png","description.txt","demo.mp4")]
        return [a,b,sample("NOVASHOP_S3_DOWN",0),sample("NOVASHOP_POSTGRES_DOWN",1),media,dict(b)]
    def test_denies_action(self):
        out=prepare(*self.fixture(),now=1001)
        self.assertIs(out["action_authorized"],False)
        self.assertEqual(out["max_attempts"],0)
        self.assertEqual(out["operational_decision"],"DENY")
    def test_stale(self):
        with self.assertRaises(ValueError):prepare(*self.fixture(),now=1021)
    def test_changed_target(self):
        a=self.fixture();a[5]["service_version"]=3
        with self.assertRaises(ValueError):prepare(*a,now=1001)
    def test_recovered_or_foreign_dependency(self):
        for i,k,v in ((2,"triggered",False),(3,"value",0),(3,"resource","production"),(1,"volume","foreign")):
            a=self.fixture();a[i][k]=v
            with self.assertRaises(ValueError):prepare(*a,now=1001)
    def test_missing_media(self):
        a=self.fixture();a[4][0]["status"]=200
        with self.assertRaises(ValueError):prepare(*a,now=1001)
if __name__=="__main__":unittest.main()
