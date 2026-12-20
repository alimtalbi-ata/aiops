import unittest
from demo_physical_receipt import summarize

def sample():
    redis={"classification":"NOVASHOP_PHYSICAL_LAB_CAMPAIGN","production_authorized":False,
           "aiops_verify_attested":False,"before":{"redis":{"triggered":False}},"during":{"redis":{"triggered":True}},"after":{"redis":{"triggered":False}}}
    s3={"classification":"NOVASHOP_S3_PHYSICAL_LAB","production_authorized":False,
        "aiops_verify_attested":False,"before":{"media":[{"status":200}]*3},"during":{"observation":{"triggered":True},"media":[{"status":503}]*3},
        "after":{"observation":{"triggered":False},"media":[{"status":200}]*3},"persistent_objects":"VERIFIED_SHA256"}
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

    def test_rejects_unrecovered_redis(self):
        a,b=sample();a["after"]["redis"]["triggered"]=True
        with self.assertRaises(ValueError):summarize(a,b)

    def test_rejects_missing_s3_http_outage(self):
        a,b=sample();b["during"]["media"][0]={"status":200}
        with self.assertRaises(ValueError):summarize(a,b)

    def test_rejects_unrecovered_s3(self):
        a,b=sample();b["after"]["observation"]["triggered"]=True
        with self.assertRaises(ValueError):summarize(a,b)

    def test_rejects_malformed_s3_baseline_and_recovery(self):
        for phase in ("before", "after"):
            with self.subTest(phase=phase):
                redis, s3 = sample()
                s3[phase]["media"][0] = None
                with self.assertRaises(ValueError):
                    summarize(redis, s3)

    def test_rejects_missing_observation(self):
        a,b=sample();a["during"]={}
        with self.assertRaises(ValueError):summarize(a,b)

if __name__=="__main__":
    unittest.main()
