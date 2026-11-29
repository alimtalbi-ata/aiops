import unittest
from enterprise_catalog_contract import catalog_projection

class CatalogContractTests(unittest.TestCase):
    def test_schema(self):
        p=catalog_projection()
        self.assertEqual(p["schema"],"enterprise-discovery/v1")
        self.assertEqual(len(p["items"]),44)
        self.assertFalse(p["inventory_authority"])
        self.assertEqual(p["asset_types"],sorted({r["asset_type"] for r in p["items"]}))
        keys=set(p["items"][0])
        for r in p["items"]:
            self.assertEqual(set(r),keys)
            self.assertIs(r["action_authorized"],False)
            self.assertIs(r["production_authorized"],False)
            self.assertEqual(r["operational_decision"],"DENY")
    def test_deterministic_and_independent(self):
        p=catalog_projection()
        self.assertEqual(p,catalog_projection())
        p["items"][0]["action_authorized"]=True
        self.assertFalse(catalog_projection()["items"][0]["action_authorized"])
if __name__=="__main__": unittest.main()
