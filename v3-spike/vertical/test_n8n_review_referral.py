"""Actual local Policy evaluator over HTTP, real proxy and fixture models."""
from contextlib import contextmanager,closing
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import json,tempfile,threading,unittest
from pathlib import Path
from unittest.mock import patch
from policy.main import Decision,evaluate
from ai_invocation_ledger import InvocationLedger
from enterprise_clock import EnterpriseClock
from hitl_demo import DurableApprovalGate
from core.v3_n8n_admission import project_admission
from test_n8n_measured_handoff import RID,ROW,TOKEN
from test_n8n_review_transport import provider
import n8n_measured_handoff as m

@contextmanager
def policy_endpoint(force=None):
    seen=[]
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            data=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            seen.append((self.path,data))
            response=force if force is not None else evaluate(Decision(**data))
            raw=json.dumps(response).encode()
            self.send_response(200);self.send_header("Content-Length",str(len(raw)));self.end_headers();self.wfile.write(raw)
        def log_message(self,*_):pass
    with ThreadingHTTPServer(("127.0.0.1",0),Handler) as server:
        th=threading.Thread(target=server.serve_forever,daemon=True);th.start()
        try:yield server.server_port,seen
        finally:server.shutdown();th.join(2)

class ReferralContract(unittest.TestCase):
    def test_dispute_real_policy_evaluation_and_durable_referral(self):
        with tempfile.TemporaryDirectory() as root:
            ledger=InvocationLedger(Path(root));gate=DurableApprovalGate(ledger.clock)
            admission=project_admission(RID,ROW)
            with provider("fixture-a","SELECT_CANDIDATE") as (a,ar),provider("fixture-c","CHALLENGE_CANDIDATE") as (c,cr):
                with patch.object(m,"get_json",return_value=admission):
                    review=ledger.execute_n8n_review(18110,TOKEN,RID,a,c)
                self.assertEqual((len(ar),len(cr)),(1,1))
            self.assertEqual(review["review"]["state"],"DISPUTED")
            with patch.object(m,"get_json",return_value=admission):
                with policy_endpoint({"state":"PASS","decision":"SIMULATE","reason":"unexpected"}) as (port,seen):
                    with self.assertRaises(ValueError):gate.refer_n8n_review(RID,18110,TOKEN,port)
                    self.assertEqual(len(seen),1)
                with policy_endpoint() as (port,seen):
                    out=gate.refer_n8n_review(RID,18110,TOKEN,port)
                    self.assertEqual(gate.refer_n8n_review(RID,18110,TOKEN,port),out)
                    self.assertEqual(len(seen),1)
                    self.assertEqual(seen[0][0],"/api/policy/check")
                    self.assertEqual(seen[0][1]["evidence_count"],0)
                    self.assertEqual(seen[0][1]["command"],"OBSERVE")
                    self.assertIs(seen[0][1]["critic_validated"],False)
            self.assertEqual(out["record"]["reason_code"],"MODEL_DISAGREEMENT")
            self.assertEqual(out["record"]["policy"]["response"]["decision"],"HUMAN_APPROVAL")
            self.assertIs(out["record"]["hitl_approval_verified"],False)
            self.assertIs(out["record"]["action_authorized"],False)
            self.assertEqual(gate.pending,{})
            self.assertEqual(DurableApprovalGate(EnterpriseClock.open_historical(Path(root))).read_n8n_referral(RID),out)
            # Reuse the already-persisted dossier; exercise actual GAMMA HTTP read.
            from http_demo import server
            from http.client import HTTPConnection
            with server(core_config=(18110,TOKEN,RID),enterprise_clock=ledger.clock) as http:
                th=threading.Thread(target=http.serve_forever,daemon=True);th.start()
                def get(path,headers=None):
                    conn=HTTPConnection("127.0.0.1",http.server_port,timeout=5)
                    try:
                        conn.request("GET",path,headers=headers or {})
                        resp=conn.getresponse();return resp.status,resp.read()
                    finally:conn.close()
                try:
                    path="/api/v1/n8n-referral?run_id="+RID
                    with patch.object(m,"get_json",return_value=admission),patch("n8n_gamma_referral.read_admission",return_value=admission):
                        status,raw=get(path)
                        self.assertEqual(status,200)
                        d=json.loads(raw)
                        self.assertEqual((d["run_id"],d["review_state"],d["reason_code"]),(RID,"DISPUTED","MODEL_DISAGREEMENT"))
                        self.assertEqual([x["successes"] for x in d["probes"]],[5,0,0])
                        self.assertEqual([x["verdict"] for x in d["invocations"]],["SELECT_CANDIDATE","CHALLENGE_CANDIDATE"])
                        self.assertIs(d["action_authorized"],False)
                        self.assertNotIn(TOKEN,raw.decode())
                        self.assertEqual(get(path,{"Origin":"http://foreign.invalid"})[0],403)
                        self.assertEqual(get("/api/v1/n8n-referral?run_id=foreign")[0],400)
                        self.assertEqual(get("/api/v1/n8n-referral?run_id=RUN-"+"B"*16)[0],503)
                        status,raw=get("/")
                        self.assertEqual(status,200)
                        self.assertIn(b'id="n8n-referral-panel"',raw)
                    with patch("n8n_gamma_referral.read_admission",return_value=dict(admission,incident_id="INC-foreign")):
                        self.assertEqual(get(path)[0],503)
                finally:http.shutdown();th.join(2)

