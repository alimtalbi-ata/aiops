import json
import threading
import unittest
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from gateway import handler

TOKEN = "a" * 64
RID = "RUN-0123456789ABCDEF"
BODY = {"event_id":"DEMO1","family":"VCENTER_API_DOWN","synthetic":True,"tenant":"synthetic-demo"}


class IntakeTest(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.saved = {}
        self.bad_readback = False
        def call(method,path,body=None):
            self.calls.append((method,path,body))
            if path == "/api/incidents":
                return {"incident_id":"INC-"+body["external_id"],"synthetic":True}
            if path == "/api/runs":
                self.saved = {"run_id":RID,"incident_id":body["incident_id"],"mode":"DEMO",
                              "scenario_id":body["scenario_id"],"status":"CREATED"}
                return self.saved
            if path == "/api/runs/"+RID:
                return {"run":dict(self.saved,mode="LIVE") if self.bad_readback else self.saved}
            raise AssertionError("unexpected path")
        self.server = ThreadingHTTPServer(("127.0.0.1",0),handler(TOKEN,call))
        self.thread = threading.Thread(target=self.server.serve_forever,daemon=True)
        self.thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.thread.join,5)
        self.addCleanup(self.server.shutdown)

    def send(self, body=BODY, token=TOKEN, path="/v3/lab/incident", method="POST"):
        conn=HTTPConnection("127.0.0.1",self.server.server_port,timeout=5)
        try:
            raw=body if isinstance(body,bytes) else json.dumps(body).encode()
            conn.request(method,path,raw,{"Content-Type":"application/json","Authorization":"Bearer "+token})
            res=conn.getresponse()
            return res.status,json.loads(res.read())
        finally:
            conn.close()

    def test_three_families(self):
        for family in ("VCENTER_API_DOWN","NAS_PROTOCOL_UNAVAILABLE","NETWORK_PACKET_LOSS"):
            status,out=self.send(dict(BODY,family=family))
            self.assertEqual(status,200)
            self.assertEqual(out["core_status"],"CREATED")
            self.assertIs(out["execution_submitted"],False)
            self.assertIs(out["production_authorized"],False)
        self.assertEqual(len(self.calls),9)
        self.assertTrue(all(x[1] in ("/api/incidents","/api/runs","/api/runs/"+RID) for x in self.calls))

    def test_auth_and_routes(self):
        for token,path in (("bad","/v3/lab/incident"),(TOKEN,"/api/runs/"+RID+"/execute"),(TOKEN,"/v3/lab/incident?x=1")):
            self.assertEqual(self.send(token=token,path=path)[0],403)
        self.assertEqual(self.calls,[])

    def test_invalid_inputs(self):
        for body in (dict(BODY,synthetic=False),dict(BODY,tenant="foreign"),dict(BODY,mode="LIVE"),
                     dict(BODY,event_id="../x"),dict(BODY,family="OTHER"),b'{"event_id":"a","event_id":"b"}',b"x"*4097):
            self.assertEqual(self.send(body)[0],400)
        self.assertEqual(self.calls,[])

    def test_stable_idempotency_key(self):
        self.assertEqual(self.send()[0],200)
        self.assertEqual(self.send()[0],200)
        self.assertEqual(self.calls[1][2],self.calls[4][2])

    def test_readback_mismatch(self):
        self.bad_readback=True
        status,out=self.send()
        self.assertEqual(status,503)
        self.assertEqual(out["state"],"UNKNOWN_BLOCKED")
        self.assertEqual(len(self.calls),3)

    def test_get_fence(self):
        self.assertEqual(self.send(path="/api/runs",method="GET")[0],403)
        self.assertEqual(self.calls,[])


if __name__ == "__main__":
    unittest.main()
