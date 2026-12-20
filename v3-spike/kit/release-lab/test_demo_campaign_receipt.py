import copy
import unittest
from demo_campaign_receipt import receipt

def fixture():
    return {"classification":"MODEL_GENERATED","production_authorized":False,
            "batches":[{"scenario_id":f"dc-{i}","signals":[
                {"classification":"MODEL_GENERATED","tenant":"lab","type":kind}
                for kind in ("metric_nominal","metric_incident","log","event")]}
                for i in range(8)]}

class CampaignReceiptTests(unittest.TestCase):
    def test_exact_32_synthetic_signals(self):
        out=receipt(fixture())
        self.assertEqual((out["scenarios"],out["signals"]),(8,32))
        self.assertFalse(out["enterprise_ingested"])
        self.assertFalse(out["production_authorized"])

    def test_rejects_missing_signal(self):
        d=fixture();d["batches"][0]["signals"].pop()
        with self.assertRaises(ValueError):receipt(d)

    def test_rejects_duplicate_scenario(self):
        d=fixture();d["batches"][1]["scenario_id"]=d["batches"][0]["scenario_id"]
        with self.assertRaises(ValueError):receipt(d)

    def test_rejects_foreign_tenant_and_classification(self):
        for field,value in (("tenant",""),("classification","REAL")):
            d=fixture();d["batches"][0]["signals"][0][field]=value
            with self.assertRaises(ValueError):receipt(d)

    def test_rejects_authority(self):
        d=fixture();d["production_authorized"]=True
        with self.assertRaises(ValueError):receipt(d)

if __name__=="__main__":
    unittest.main()
