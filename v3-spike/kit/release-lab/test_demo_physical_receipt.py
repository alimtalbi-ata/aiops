import unittest
from demo_physical_receipt import summarize

def sample():
    redis={"classification":"NOVASHOP_PHYSICAL_LAB_CAMPAIGN","production_authorized":False,
           "aiops_verify_attested":False,"before":{},"during":{"redis":{"triggered":True}},"after":{}}
    s3={"classification":"NOVASHOP_S3_PHYSICAL_LAB","production_authorized":False,
        "aiops_verify_attested":False,"before":{},"during":{"observation":{"triggered":True}},
        "after":{},"persistent_objects":"VERIFIED_SHA256"}
    return redis,s3

class PhysicalReceiptTests(unittest.TestCase):
    def test_receipts_never_attest_enterprise(self):
        r=summarize(*sample())
        self.assertFalse(r["enterprise_readback_qualified"])
        self.assertFalse(r["gamma_readback_qualified"])
        self.assertFalse(r["s3_publication_reported"])
        self.assertEqual(len(r["s3_sha256"]),64)

    def test_rejects_unverified_storage(self):
        a,b=sample();b["persistent_objects"]="UNKNOWN"
        with self.assertRaises(ValueError):summarize(a,b)

    def test_rejects_unsafe_authority(self):
        a,b=sample();a["production_authorized"]=True
        with self.assertRaises(ValueError):summarize(a,b)

    def test_rejects_missing_observation(self):
        a,b=sample();a["during"]={}
        with self.assertRaises(ValueError):summarize(a,b)

if __name__=="__main__":
    unittest.main()
