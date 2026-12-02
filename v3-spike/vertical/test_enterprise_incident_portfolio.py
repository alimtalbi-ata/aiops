import unittest
from enterprise_incident_portfolio import list_enterprise_incidents,get_enterprise_incident

class EnterprisePortfolioTests(unittest.TestCase):
    def test_inventory(self):
        rows=list_enterprise_incidents()
        self.assertEqual(len(rows),72)
        self.assertEqual(len({r["incident_type"] for r in rows}),72)
        for row in rows:
            self.assertIs(row["action_authorized"],False)
            self.assertIs(row["production_authorized"],False)
            self.assertEqual(row["operational_decision"],"DENY")
    def test_domains(self):
        for key in ("ESXI_HOST_DOWN","NOVA_COMPUTE_DOWN","BGP_SESSION_DOWN","LB_BACKEND_DOWN","FIREWALL_FLOW_DENIED","SAN_LATENCY","HTTP_LATENCY"):
            with self.subTest(key=key):
                row=get_enterprise_incident(key)
                self.assertIn(row,list_enterprise_incidents(row["domain"]))
    def test_extended_inventory_has_no_action_authority(self):
        for kind in ["SAN_REPLICATION_LAG","SAN_FABRIC_FAULT","NAS_PROTOCOL_UNAVAILABLE","NAS_QUOTA_EXHAUSTION","NAS_NODE_FAILURE","NAS_LATENCY","NAS_SNAPSHOT_FAILURE","OBJECT_API_ERRORS","OBJECT_CAPACITY","OBJECT_REDUNDANCY_LOSS","OBJECT_REPLICATION_LAG","OBJECT_AUTH_FAILURE","DHCP_POOL_EXHAUSTION","DHCP_SERVICE_DOWN","WAN_LATENCY","VLAN_CONFIGURATION_MISMATCH","WINDOWS_SERVICE_DOWN","LINUX_SERVICE_DOWN","K8S_NODE_NOT_READY","K8S_UNSCHEDULABLE"]:
            row=get_enterprise_incident(kind)
            self.assertEqual(row["maturity"],"PLANNED")
            self.assertIsNone(row["candidate"])
            self.assertIn(row,list_enterprise_incidents(row["domain"]))
        from incident_adapter_contract import INCIDENT_TYPES,KNOWN_LAB_CANDIDATES
        self.assertTrue(set(["SAN_REPLICATION_LAG","SAN_FABRIC_FAULT","NAS_PROTOCOL_UNAVAILABLE","NAS_QUOTA_EXHAUSTION","NAS_NODE_FAILURE","NAS_LATENCY","NAS_SNAPSHOT_FAILURE","OBJECT_API_ERRORS","OBJECT_CAPACITY","OBJECT_REDUNDANCY_LOSS","OBJECT_REPLICATION_LAG","OBJECT_AUTH_FAILURE","DHCP_POOL_EXHAUSTION","DHCP_SERVICE_DOWN","WAN_LATENCY","VLAN_CONFIGURATION_MISMATCH","WINDOWS_SERVICE_DOWN","LINUX_SERVICE_DOWN","K8S_NODE_NOT_READY","K8S_UNSCHEDULABLE"])<=INCIDENT_TYPES)
        self.assertFalse(set(["SAN_REPLICATION_LAG","SAN_FABRIC_FAULT","NAS_PROTOCOL_UNAVAILABLE","NAS_QUOTA_EXHAUSTION","NAS_NODE_FAILURE","NAS_LATENCY","NAS_SNAPSHOT_FAILURE","OBJECT_API_ERRORS","OBJECT_CAPACITY","OBJECT_REDUNDANCY_LOSS","OBJECT_REPLICATION_LAG","OBJECT_AUTH_FAILURE","DHCP_POOL_EXHAUSTION","DHCP_SERVICE_DOWN","WAN_LATENCY","VLAN_CONFIGURATION_MISMATCH","WINDOWS_SERVICE_DOWN","LINUX_SERVICE_DOWN","K8S_NODE_NOT_READY","K8S_UNSCHEDULABLE"]) & set(KNOWN_LAB_CANDIDATES))
    def test_unknown(self):
        with self.assertRaises(ValueError): get_enterprise_incident("UNKNOWN")
if __name__=="__main__": unittest.main()
