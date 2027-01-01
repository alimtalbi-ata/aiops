import http.client
import json
import threading
import unittest
from http.server import ThreadingHTTPServer
from http_demo import Handler

class DiscoveryHTTPTests(unittest.TestCase):
    def setUp(self):
        self.http=ThreadingHTTPServer(("127.0.0.1",0),Handler)
        self.thread=threading.Thread(target=self.http.serve_forever,daemon=True)
        self.thread.start()
        self.addCleanup(self.close)
    def close(self):
        self.http.shutdown()
        self.http.server_close()
        self.thread.join()
    def read(self,headers=None):
        c=http.client.HTTPConnection("127.0.0.1",self.http.server_port,timeout=5)
        try:
            c.request("GET","/api/v1/enterprise-discovery",headers=headers or {})
            r=c.getresponse()
            return r.status,json.loads(r.read())
        finally:
            c.close()
    def test_projection(self):
        status,p=self.read()
        self.assertEqual(status,200)
        self.assertEqual(p["schema"],"enterprise-discovery/v1")
        from enterprise_incident_portfolio import list_enterprise_incidents
        expected = {r["incident_type"] for r in list_enterprise_incidents()}
        self.assertEqual(len(expected), 78)
        self.assertCountEqual([r["incident_type"] for r in p["items"]], expected)
        self.assertEqual({k:len(v) for k,v in p["scenario_links_by_campaign"].items()},
                         {"ENTERPRISE_EXPANDED_V2":16, "ENTERPRISE_DATACENTER_V3":27})
        self.assertEqual(len(p["scenario_links"]),16)
        self.assertFalse(p["inventory_authority"])
        for row in p["items"]+p["scenario_links"]:
            self.assertFalse(row["action_authorized"])
            self.assertFalse(row["production_authorized"])
        inventory={r["incident_type"]:r for r in p["items"]}
        for row in p["storage_reference"]["incidents"]:
            self.assertEqual(inventory[row["canonical_incident_type"]]["domain"],"storage")
        for kind in ("DHCP_POOL_EXHAUSTION","VLAN_CONFIGURATION_MISMATCH","WINDOWS_SERVICE_DOWN","K8S_NODE_NOT_READY"):
            self.assertEqual(inventory[kind]["maturity"],"PLANNED")
            self.assertIsNone(inventory[kind]["candidate"])
        self.assertEqual(self.read(),(200,p))
    def test_foreign_origin(self):
        status,p=self.read({"Origin":"https://foreign.invalid"})
        self.assertEqual(status,503)
        self.assertEqual(p["operational_decision"],"DENY")
        self.assertNotIn("items",p)
