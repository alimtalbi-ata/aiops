import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from core_read import read_run

class CoreReadTests(unittest.TestCase):
    def test_http_contract(self):
        payload = {"run":{"run_id":"RUN-01","incident_id":"INC-01","mode":"DEMO","status":"CREATED"},
                   "data_classification":"SYNTHETIC_CANONICAL_RUN","runtime_authenticated":False,
                   "tenant_acl_qualified":False,"live_remediation_authorized":False}
        calls = []
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                calls.append((self.path,self.headers.get("Authorization")))
                raw=json.dumps(payload).encode()
                self.send_response(200)
                self.send_header("Content-Length",str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
        with ThreadingHTTPServer(("127.0.0.1",0),Handler) as server:
            thread=threading.Thread(target=server.serve_forever,daemon=True)
            thread.start()
            try:
                result=read_run(server.server_port,"x"*32,"RUN-01")
                self.assertEqual(result["policy"],"DENY")
                self.assertEqual(result["run"]["incident_id"],"INC-01")
                self.assertEqual(calls[0],("/api/noc/runs/RUN-01","Bearer "+"x"*32))
                for key,value in [("mode","LIVE"),("run_id","RUN-02")]:
                    old=payload["run"][key]
                    payload["run"][key]=value
                    with self.assertRaises(ValueError):
                        read_run(server.server_port,"x"*32,"RUN-01")
                    payload["run"][key]=old
                with self.assertRaises(ValueError):
                    read_run(7770,"x"*32,"RUN-01")
            finally:
                server.shutdown()
                thread.join(5)


class CatalogueReadTests(unittest.TestCase):
    def test_strict_catalogue_projection(self):
        from copy import deepcopy
        from unittest.mock import patch
        from core_read import read_catalog
        item={"run_id":"RUN-"+"A"*16,"incident_id":"INC-CI-INGEST-"+"a"*32,
              "mode":"DEMO","status":"CREATED","severity":"P2",
              "created_at":"2026-01-01T10:00:00+00:00"}
        data={"classification":"SYNTHETIC_GAMMA_INCIDENT_CATALOG","items":[item],
              "bounded":True,"limit":50,"truncated":False,"production_authorized":False,
              "tenant_acl_qualified":False,"operational_decision":"DENY"}
        with patch("core_read.get_json",return_value=data) as get:
            self.assertEqual(read_catalog(1810,"x"*32),data)
            get.assert_called_once_with(1810,"x"*32,"/api/noc/incident-catalog")
        for field,value in (("mode","LIVE"),("run_id","RUN-FOREIGN"),("incident_id","INC-OTHER"),
                            ("severity","unknown"),("created_at","2026-01-01T00:00:00"),
                            ("payload",{"private":"not allowed"})):
            with self.subTest(field=field):
                invalid=deepcopy(data)
                invalid["items"][0][field]=value
                with patch("core_read.get_json",return_value=invalid),self.assertRaises(ValueError):
                    read_catalog(1810,"x"*32)
        for field,value in (("production_authorized",True),("tenant_acl_qualified",True),
                            ("bounded",False),("items",[item,item]),("items",[item]*51)):
            with self.subTest(field=field):
                invalid=deepcopy(data)
                invalid[field]=value
                with patch("core_read.get_json",return_value=invalid),self.assertRaises(ValueError):
                    read_catalog(1810,"x"*32)
