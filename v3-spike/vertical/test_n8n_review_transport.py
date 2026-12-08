"""Real HTTP transport, disposable real proxy, model and Core fixtures only."""
import json,threading,unittest
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from unittest.mock import patch
from core.v3_n8n_admission import project_admission
from test_n8n_measured_handoff import RID,ROW,TOKEN
import n8n_measured_handoff as m

@contextmanager
def provider(model,verdict):
    requests=[]
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            data=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            requests.append((self.path,data))
            answer={"candidate_id":"C001","evidence_ids":["O001","O002","O003"],"verdict":verdict}
            if verdict=="ABSTAIN": answer={"candidate_id":None,"evidence_ids":[],"verdict":"ABSTAIN"}
            payload=json.dumps({"model":model,"choices":[{"finish_reason":"stop","message":{"content":json.dumps(answer)}}],
                                "usage":{"prompt_tokens":10,"completion_tokens":5,"total_tokens":15}}).encode()
            self.send_response(200);self.send_header("Content-Length",str(len(payload)));self.end_headers();self.wfile.write(payload)
        def log_message(self,*_):pass
    with ThreadingHTTPServer(("127.0.0.1",0),Handler) as server:
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:yield {"endpoint":f"http://127.0.0.1:{server.server_port}/v1/chat/completions","model":model},requests
        finally:server.shutdown();thread.join(2)

class TransportHandoff(unittest.TestCase):
    def test_existing_review_through_http_not_mocked_call(self):
        admission=project_admission(RID,ROW)
        with provider("fixture-a","SELECT_CANDIDATE") as (a,ar),provider("fixture-c","AGREE_CANDIDATE") as (c,cr):
            with patch.object(m,"get_json",return_value=admission),patch.object(m.EnterpriseProxy,"restore",side_effect=AssertionError("action forbidden")):
                out=m.review_only(18110,TOKEN,RID,a,c)
        self.assertEqual((len(ar),len(cr)),(1,1))
        self.assertEqual(out["state"],"OBSERVATION_SUPPORTED")
        self.assertEqual((out["run_id"],out["incident_id"]),(RID,ROW[1]))
        self.assertEqual(out["model_transport_invocations"],2)
        for calls in (ar,cr):
            path,body=calls[0]
            self.assertEqual(path,"/v1/chat/completions")
            self.assertIn("disposable local UDP echo, HTTP management or share-read proxy",body["messages"][0]["content"])
            candidate=json.loads(body["messages"][1]["content"])["candidates"][0]
            self.assertEqual(candidate["successful_probes"],{"baseline":5,"incident":0,"fresh":0})
            self.assertEqual(candidate["evidence_ids"],["O001","O002","O003"])
        self.assertEqual([x["prompt_version"] for x in out["review_bundle"]["review"]["invocations"]],["E33_V2","E33_V2"])
        self.assertEqual(out["receipt_sha256"],m.digest({k:v for k,v in out.items() if k!="receipt_sha256"}))
        for key in ("persisted_evidence","durable_review_persisted","action_authorized","execution_submitted","production_authorized","live_freshness_attested"):
            self.assertIs(out[key],False)
    def test_abstention_does_not_call_critic(self):
        with provider("fixture-a","ABSTAIN") as (a,ar),provider("fixture-c","AGREE_CANDIDATE") as (c,cr):
            with patch.object(m,"get_json",return_value=project_admission(RID,ROW)):
                out=m.review_only(18110,TOKEN,RID,a,c)
        self.assertEqual((len(ar),len(cr)),(1,0))
        self.assertEqual(out["state"],"UNKNOWN")
