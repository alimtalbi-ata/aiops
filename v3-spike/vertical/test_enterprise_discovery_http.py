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
        self.assertEqual(len(p["items"]),44)
        self.assertEqual(len(p["scenario_links"]),16)
        self.assertFalse(p["inventory_authority"])
        for row in p["items"]+p["scenario_links"]:
            self.assertFalse(row["action_authorized"])
            self.assertFalse(row["production_authorized"])
        self.assertEqual(self.read(),(200,p))
    def test_foreign_origin(self):
        status,p=self.read({"Origin":"https://foreign.invalid"})
        self.assertEqual(status,503)
        self.assertEqual(p["operational_decision"],"DENY")
        self.assertNotIn("items",p)
