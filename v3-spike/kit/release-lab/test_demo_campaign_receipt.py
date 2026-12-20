import unittest
from demo_campaign_receipt import receipt

def fixture():
    return {"classification":"MODEL_GENERATED","production_authorized":False,
            "batches":[[
                {"id":f"dc-{i}-{j}","synthetic":True,"tenant":"synthetic-demo","kind":kind}
                for j,kind in enumerate(("metric","metric","log","event"))]
                for i in range(8)]}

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

    def test_rejects_authority(self):
        d=fixture();d["production_authorized"]=True
        with self.assertRaises(ValueError):receipt(d)

if __name__=="__main__":
    unittest.main()
