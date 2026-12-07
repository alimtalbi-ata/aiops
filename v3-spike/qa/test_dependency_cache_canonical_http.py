"""Loopback HTTP tests of the exact Policy reader; no live platform writes."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest

from dependency_cache_canonical_readback import reread_private_snapshot
from dependency_cache_canonical_snapshot import FILENAME, seal
from policy.lab_authority import request_json
from policy.test_e32_cache_admission import fixture
from test_dependency_cache_canonical_readback import SHA, joined_fixture

TOKEN = "1234abcd" * 8


class CanonicalHTTPTest(unittest.TestCase):
    def setUp(self):
        packet,self.core,self.rows=fixture()
        self.plan=packet["prepared"]
        self.review=packet["snapshot"]["record"]
        self.joined=joined_fixture(self.plan)
        self.rid=self.plan["run_id"]
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.file=Path(tmp.name)/FILENAME
        seal(self.file,self.plan,self.review,SHA)
        self.calls=[]
        self.received=[]
        self.env={"AIOPS_V3_E32_CANONICAL_RECEIPT_READER":"1","V3_LAB_TOKEN":TOKEN}
        self.core_path="/api/noc/runs/"+self.rid+"?include_ingestion_scenario=true"
        self.evidence_path="/internal/evidence/e32-cache/"+self.rid
        outer=self
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*_args):
                pass
            def do_GET(self):
                outer.received.append((self.command,self.path))
                if self.headers.get("Authorization")!="Bearer "+TOKEN:
                    self.send_error(401)
                    return
                if self.path==outer.core_path:
                    reply={"run":outer.core,"data_classification":"SYNTHETIC_CANONICAL_RUN",
                           "live_remediation_authorized":False,"tenant_acl_qualified":False,
                           "runtime_authenticated":False}
                elif self.path==outer.evidence_path:
                    reply={"items":outer.rows}
                else:
                    self.send_error(404)
                    return
                body=json.dumps(reply).encode()
                self.send_response(200)
                self.send_header("Content-Length",str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            def do_POST(self):
                outer.received.append((self.command,self.path))
                self.send_error(405)
        server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
        self.port=server.server_port
        thread=Thread(target=server.serve_forever,args=(0.01,),daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)

    def transport(self,host,port,path,token,body=None):
        self.calls.append((host,port,path,body))
        return request_json("127.0.0.1",self.port,path,token,body)

    def read(self):
        return reread_private_snapshot(self.joined,self.file,SHA,self.env,transport=self.transport)

    def test_exact_private_snapshot_with_three_authenticated_gets(self):
        before=self.file.stat().st_mtime_ns
        view=self.read()
        self.assertEqual(self.calls,[("core",810,self.core_path,None),
            ("evidence",812,self.evidence_path,None),("core",810,self.core_path,None)])
        self.assertEqual(self.received,[("GET",p) for _,_,p,_ in self.calls])
        self.assertEqual(view["original_signals"],self.review["binding"]["bindings"])
        self.assertNotIn(TOKEN,str(view))
        self.assertNotIn("payload':",str(view))
        self.assertFalse(view["signed_installation_qualified"])
        self.assertEqual(self.file.stat().st_mtime_ns,before)

    def test_action_role_rejected_before_backend(self):
        self.env["V3_E32_CACHE_ISSUER_TOKEN"]="b"*64
        with self.assertRaisesRegex(ValueError,"read-only"):
            self.read()
        self.assertEqual(self.received,[])

    def test_wrong_credential_refused_without_second_read(self):
        self.env["V3_LAB_TOKEN"]="b"*64
        with self.assertRaisesRegex(ValueError,"input unavailable"):
            self.read()
        self.assertEqual(self.received,[("GET",self.core_path)])

    def test_wrong_plan_fails_before_network(self):
        self.joined["plan_sha256"]="b"*64
        with self.assertRaisesRegex(ValueError,"match joined"):
            self.read()
        self.assertEqual(self.received,[])
