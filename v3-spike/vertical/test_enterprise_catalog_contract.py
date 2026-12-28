import unittest
from enterprise_catalog_contract import catalog_projection

class CatalogContractTests(unittest.TestCase):
    def test_schema(self):
        p=catalog_projection()
        self.assertEqual(p["schema"],"enterprise-discovery/v1")
        self.assertEqual(len(p["items"]),78)
        self.assertFalse(p["inventory_authority"])
        self.assertEqual(p["asset_types"],sorted({r["asset_type"] for r in p["items"]}))
        keys=set(p["items"][0])
        for r in p["items"]:
            self.assertEqual(set(r),keys)
            self.assertIs(r["action_authorized"],False)
            self.assertIs(r["production_authorized"],False)
            self.assertEqual(r["operational_decision"],"DENY")
    def test_campaign_links_match_discovery(self):
        from enterprise_catalog_v2 import VERSION as V2
        from enterprise_datacenter_scenarios import VERSION as V3
        from enterprise_scenario_crosswalk import scenario_crosswalk
        p=catalog_projection()
        links=p["scenario_links_by_campaign"]
        self.assertEqual(set(links),{V2,V3})
        self.assertEqual(links[V2],scenario_crosswalk())
        self.assertEqual(len(links[V2]),16)
        self.assertEqual(len(links[V3]),14)
        self.assertTrue(all(row["incident_type"] is not None for rows in links.values() for row in rows))
        ids={r["incident_type"] for r in p["items"]}
        for rows in links.values():
            for row in rows:
                self.assertTrue(row["incident_type"] is None or row["incident_type"] in ids)
                self.assertIs(row["action_authorized"],False)
                self.assertIs(row["production_authorized"],False)
                self.assertEqual(row["operational_decision"],"DENY")
    def test_deterministic_and_independent(self):
        p=catalog_projection()
        self.assertEqual(p,catalog_projection())
        p["items"][0]["action_authorized"]=True
        self.assertFalse(catalog_projection()["items"][0]["action_authorized"])
    def test_storage_reference_is_canonical_and_read_only(self):
        p=catalog_projection()
        storage=p["storage_reference"]
        self.assertEqual(storage["schema"],"storage-reference/v1")
        self.assertIs(storage["inventory_authority"],False)
        self.assertEqual(len(storage["platforms"]),15)
        self.assertEqual(len(storage["incidents"]),16)
        canonical={r["incident_type"]:r for r in p["items"]}
        for row in storage["incidents"]:
            self.assertIs(row["action_authorized"],False)
            self.assertIs(row["production_authorized"],False)
            self.assertEqual(row["operational_decision"],"DENY")
            target=row["canonical_incident_type"]
            self.assertIsNotNone(target)
            self.assertEqual(canonical[target]["domain"],"storage")
        storage["incidents"][0]["action_authorized"]=True
        self.assertIs(catalog_projection()["storage_reference"]["incidents"][0]["action_authorized"],False)

    def test_domain_coverage_derived_from_canonical_links(self):
        p=catalog_projection()
        coverage=p["coverage"]
        self.assertEqual(coverage["classification"],"DOCUMENTATION_AND_MODELED_LINKS_ONLY")
        self.assertIs(coverage["runtime_qualification_attested"],False)
        self.assertIs(coverage["inventory_authority"],False)
        self.assertIs(coverage["action_authorized"],False)
        self.assertIs(coverage["production_authorized"],False)
        self.assertEqual(coverage["operational_decision"],"DENY")
        rows=coverage["by_domain"]
        self.assertEqual([r["domain"] for r in rows],sorted({r["domain"] for r in p["items"]}))
        links=[link for batch in p["scenario_links_by_campaign"].values() for link in batch if link["incident_type"] is not None]
        for row in rows:
            ids={r["incident_type"] for r in p["items"] if r["domain"]==row["domain"]}
            linked=[r for r in links if r["incident_type"] in ids]
            self.assertEqual(row["documented_types"],len(ids))
            self.assertEqual(row["modeled_types"],len({r["incident_type"] for r in linked}))
            self.assertEqual(row["modeled_scenarios"],len(linked))
            self.assertEqual(row["types_without_modeled_link"],len(ids)-row["modeled_types"])
        self.assertEqual(sum(r["documented_types"] for r in rows),78)
        self.assertEqual(sum(r["modeled_scenarios"] for r in rows),30)
        self.assertEqual(sum(r["modeled_types"] for r in rows),len({r["incident_type"] for r in links}))
        self.assertEqual(p,catalog_projection())
        rows.clear()
        self.assertTrue(catalog_projection()["coverage"]["by_domain"])

if __name__=="__main__": unittest.main()
