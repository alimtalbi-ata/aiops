import unittest
from enterprise_catalog_v2 import BY_ID
from enterprise_scenario_crosswalk import scenario_crosswalk, LINKS
from enterprise_incident_portfolio import get_enterprise_incident

class CrosswalkTests(unittest.TestCase):
    def test_complete(self):
        rows=scenario_crosswalk()
        self.assertEqual(len(rows),len(BY_ID))
        self.assertEqual({r["scenario_id"] for r in rows},set(BY_ID))
        self.assertEqual(sum(r["incident_type"] is not None for r in rows),len(LINKS))
    def test_authority(self):
        for r in scenario_crosswalk():
            self.assertFalse(r["action_authorized"])
            self.assertFalse(r["production_authorized"])
            self.assertEqual(r["operational_decision"],"DENY")
            self.assertEqual(r["classification"],"MODEL_GENERATED")
            if r["incident_type"]:
                get_enterprise_incident(r["incident_type"])
                self.assertEqual(r["relationship"],"RELATED_NOT_EQUIVALENT")
            else:
                self.assertEqual(r["relationship"],"UNMAPPED")
