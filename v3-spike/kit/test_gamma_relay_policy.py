"""Exercise the actual packaged relay over loopback with a stub upstream."""
import importlib.util
import json
import os
from pathlib import Path
import sys
import threading
import types
import unittest
from unittest.mock import patch
from urllib.request import build_opener, ProxyHandler, Request
from urllib.error import HTTPError

TOKEN="a"*64
RUN="RUN-0123456789ABCDEF"
REF="EVD-0123456789ABCDEF"
GATE="/api/runs/"+RUN+"/gates"


class GammaRelayPolicyTest(unittest.TestCase):
    def setUp(self):
        clock=types.ModuleType("enterprise_clock")
        clock.EnterpriseClock=object
        demo=types.ModuleType("http_demo")
        demo.server=lambda *args,**kwargs: None
        spec=importlib.util.spec_from_file_location("gamma_container_test",Path(__file__).with_name("gamma-container.py"))
        self.module=importlib.util.module_from_spec(spec)
        with patch.dict(os.environ,{"AIOPS_INTERNAL_TOKEN":TOKEN}),patch.dict(sys.modules,{"enterprise_clock":clock,"http_demo":demo}),patch.object(sys,"path",list(sys.path)):
            spec.loader.exec_module(self.module)
        self.server=self.module.ThreadingHTTPServer(("127.0.0.1",0),self.module.Relay)
        self.module.PORTS[self.server.server_port]=self.module.PORTS[18110]
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True)
        self.thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.thread.join,5)
        self.addCleanup(self.server.shutdown)
        p=patch.object(self.module,"HTTPConnection")
        self.upstream=p.start()
        self.addCleanup(p.stop)
        self.conn=self.upstream.return_value
        self.conn.getresponse.return_value.status=200
        self.conn.getresponse.return_value.read.return_value=b'{"result":"PASS"}'
        self.opener=build_opener(ProxyHandler({}))

    def call(self,path=GATE,body=None,token=TOKEN,method="POST"):
        data=json.dumps({"stage":"POLICY","evidence_ids":[REF]} if body is None else body).encode() if method=="POST" else None
        req=Request("http://127.0.0.1:"+str(self.server.server_port)+path,data=data,method=method,
                    headers={"Authorization":"Bearer "+token,"Content-Type":"application/json"})
        try:
            with self.opener.open(req,timeout=5) as response:
                return response.status
        except HTTPError as exc:
            with exc:
                return exc.code

    def test_exact_authenticated_policy_route(self):
        self.assertEqual(self.call(),200)
        self.upstream.assert_called_once_with("core",810,timeout=5)
        args,kw=self.conn.request.call_args
        self.assertEqual(args,("POST",GATE))
        self.assertEqual(json.loads(kw["body"]),{"stage":"POLICY","evidence_ids":[REF]})
        self.assertEqual(kw["headers"]["Authorization"],"Bearer "+TOKEN)

    def test_wrong_token_and_routes_never_reach_core(self):
        for path,token,method in ((GATE,"wrong","POST"),(GATE,TOKEN,"GET"),
                ("/api/runs/RUN-CI-CONTEXT/gates",TOKEN,"POST"),
                (GATE+"?x=1",TOKEN,"POST"),("/api/runs/"+RUN+"/e17-change",TOKEN,"POST"),
                ("/api/runs/"+RUN+"/commands",TOKEN,"POST")):
            with self.subTest(path=path,method=method):
                self.assertEqual(self.call(path=path,token=token,method=method),503)
        self.upstream.assert_not_called()

    def test_wrong_body_never_reaches_core(self):
        for body in ({"stage":"EXECUTE","evidence_ids":[REF]},
                     {"stage":"POLICY","evidence_ids":[REF],"decision":"ALLOW"},
                     {"stage":"POLICY","evidence_ids":[]},
                     {"stage":"POLICY","evidence_ids":[REF,REF]},
                     {"stage":"POLICY","evidence_ids":["foreign"]},
                     {"stage":"POLICY","evidence_ids":[f"EVD-{i:016X}" for i in range(21)]}):
            with self.subTest(body=body):
                self.assertEqual(self.call(body=body),503)
        self.upstream.assert_not_called()

    def test_exact_authenticated_read_only_catalogue(self):
        path="/api/noc/incident-catalog"
        self.assertEqual(self.call(path=path,method="GET"),200)
        self.upstream.assert_called_once_with("core",810,timeout=5)
        args,kw=self.conn.request.call_args
        self.assertEqual(args,("GET",path))
        self.assertIsNone(kw["body"])
        self.assertEqual(kw["headers"]["Authorization"],"Bearer "+TOKEN)

    def test_exact_authenticated_ingestion_readback(self):
        path="/api/noc/runs/"+RUN+"?include_ingestion_scenario=true"
        self.assertEqual(self.call(path=path,method="GET"),200)
        args,kw=self.conn.request.call_args
        self.assertEqual(args,("GET",path))
        self.assertEqual(kw["headers"]["Authorization"],"Bearer "+TOKEN)

    def test_ingestion_readback_rejects_foreign_query_and_token(self):
        path="/api/noc/runs/"+RUN+"?include_ingestion_scenario=true"
        for route,token in ((path,"wrong"),(path+"&tenant=other",TOKEN),
                            (path.replace("true","false"),TOKEN),
                            (path.replace("true","true%26x=1"),TOKEN),
                            ("/api/noc/runs/"+RUN+"/e17-receipt?include_ingestion_scenario=true",TOKEN)):
            with self.subTest(route=route):
                self.assertEqual(self.call(path=route,token=token,method="GET"),503)
        self.upstream.assert_not_called()

    def test_catalogue_rejects_noncanonical_or_unauthorized_requests(self):
        path="/api/noc/incident-catalog"
        for route,token,method in ((path,"wrong","GET"),(path,TOKEN,"POST"),
                (path+"?limit=100",TOKEN,"GET"),(path+"/",TOKEN,"GET"),
                (path+"/e17-receipt",TOKEN,"GET"),(path+"%2f",TOKEN,"GET"),
                ("/api/noc/runs",TOKEN,"GET")):
            with self.subTest(path=route,method=method):
                self.assertEqual(self.call(path=route,token=token,method=method),503)
        self.upstream.assert_not_called()
