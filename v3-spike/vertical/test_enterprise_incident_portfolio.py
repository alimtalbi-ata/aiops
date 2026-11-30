import unittest
from enterprise_incident_portfolio import list_enterprise_incidents,get_enterprise_incident

class EnterprisePortfolioTests(unittest.TestCase):
    def test_inventory(self):
        rows=list_enterprise_incidents()
        self.assertEqual(len(rows),44)
        self.assertEqual(len({r["incident_type"] for r in rows}),44)
        for row in rows:
            self.assertIs(row["action_authorized"],False)
            self.assertIs(row["production_authorized"],False)
            self.assertEqual(row["operational_decision"],"DENY")
    def test_domains(self):
        for key in ("ESXI_HOST_DOWN","NOVA_COMPUTE_DOWN","BGP_SESSION_DOWN","LB_BACKEND_DOWN","FIREWALL_FLOW_DENIED","SAN_LATENCY","HTTP_LATENCY"):
            with self.subTest(key=key):
                row=get_enterprise_incident(key)
                self.assertIn(row,list_enterprise_incidents(row["domain"]))
    def test_unknown(self):
        with self.assertRaises(ValueError): get_enterprise_incident("UNKNOWN")
if __name__=="__main__": unittest.main()
