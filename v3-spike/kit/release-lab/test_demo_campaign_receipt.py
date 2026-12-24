import unittest
from demo_campaign_receipt import receipt, SCENARIO_ROOTS

def fixture():
    return {"classification":"MODEL_GENERATED","production_authorized":False,
            "batches":[[
                {"id":f"datacenter-v3-1-{scenario.lower()}-{('baseline','incident','log','event')[j]}",
                 "source":"datacenter-enterprise-v3","synthetic":True,"tenant":"synthetic-demo","kind":kind,
                 "resource":root,"enterprise":{"asset_id":root,
                 "scenario":{"classification":"MODEL_GENERATED","campaign":"ENTERPRISE_DATACENTER_V3",
                             "scenario_id":scenario,"tick":1,
                             "phase":("baseline","incident","log","event")[j]}}}
                for j,kind in enumerate(("metric","metric","log","event"))]
                for scenario,root in SCENARIO_ROOTS.items()]}

class CampaignReceiptTests(unittest.TestCase):
    def test_exact_32_synthetic_signals(self):
        out=receipt(fixture())
        self.assertEqual((out["scenarios"],out["signals"]),(8,32))
        self.assertFalse(out["enterprise_ingested"])
        self.assertFalse(out["production_authorized"])

    def test_rejects_missing_signal(self):
        d=fixture();d["batches"][0].pop()
        with self.assertRaises(ValueError):receipt(d)

    def test_rejects_duplicate_record_id(self):
        d=fixture();d["batches"][1][0]["id"]=d["batches"][0][0]["id"]
        with self.assertRaises(ValueError):receipt(d)

    def test_rejects_foreign_tenant_and_synthetic(self):
        for field,value in (("tenant","other"),("synthetic",False)):
            d=fixture();d["batches"][0][0][field]=value
            with self.assertRaises(ValueError):receipt(d)

    def test_rejects_wrong_kinds(self):
        d=fixture();d["batches"][0][0]["kind"]="event"
        with self.assertRaises(ValueError):receipt(d)

    def test_rejects_mixed_scenario(self):
        d=fixture();d["batches"][0][1]["enterprise"]["scenario"]["scenario_id"]="DC_7"
        with self.assertRaises(ValueError):receipt(d)

    def test_rejects_whole_foreign_scenario(self):
        d=fixture()
        for row in d["batches"][0]:
            row["enterprise"]["scenario"]["scenario_id"]="DC_FOREIGN"
        with self.assertRaises(ValueError):receipt(d)

    def test_rejects_whole_foreign_root(self):
        d=fixture()
        for row in d["batches"][0]:
            row["resource"]=row["enterprise"]["asset_id"]="NODE-CI-ENT-NAS-LYO"
        with self.assertRaisesRegex(ValueError,"scenario root"):receipt(d)

    def test_rejects_foreign_source_or_event_id(self):
        for key in ("source","id"):
            d=fixture()
            d["batches"][0][0][key]="foreign"
            with self.subTest(key=key),self.assertRaisesRegex(ValueError,"source or record identity"):
                receipt(d)

    def test_rejects_mixed_tick(self):
        d=fixture();d["batches"][0][1]["enterprise"]["scenario"]["tick"]=2
        with self.assertRaises(ValueError):receipt(d)

    def test_rejects_mixed_asset(self):
        d=fixture();d["batches"][0][1]["enterprise"]["asset_id"]="foreign"
        with self.assertRaises(ValueError):receipt(d)

    def test_rejects_authority(self):
        d=fixture();d["production_authorized"]=True
        with self.assertRaises(ValueError):receipt(d)

if __name__=="__main__":
    unittest.main()

