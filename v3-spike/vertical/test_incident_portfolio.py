import unittest
from incident_portfolio import list_incident_types, get_incident_type

class PortfolioTests(unittest.TestCase):
    def test_domains(self):
        rows=list_incident_types()
        self.assertEqual(len(rows),8)
        self.assertEqual(len({r["domain"] for r in rows}),8)
        for row in rows:
            self.assertFalse(row["action_authorized"])
            self.assertFalse(row["production_authorized"])
            self.assertEqual(row["operational_decision"],"DENY")
            self.assertEqual(get_incident_type(row["incident_type"]),row)
            self.assertEqual(list_incident_types(row["domain"]),[row])
    def test_unknown(self):
        with self.assertRaises(ValueError):
            get_incident_type("UNKNOWN")
    def test_isolation(self):
        row=get_incident_type("CPU_SATURATION")
        row["action_authorized"]=True
        self.assertFalse(get_incident_type("CPU_SATURATION")["action_authorized"])
if __name__=="__main__": unittest.main()
