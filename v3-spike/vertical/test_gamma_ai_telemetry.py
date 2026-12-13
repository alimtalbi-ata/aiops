import tempfile,unittest,json,threading
from contextlib import closing
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from ai_invocation_ledger import InvocationLedger
from enterprise_clock import EnterpriseClock
from gamma_ai_telemetry import snapshot,decision_snapshot
from test_historical_analyst_critic import HistoricalAnalystCriticTest
from test_dual_model_advisory import provider
from http_demo import server

def fixture(ledger):
    history=HistoricalAnalystCriticTest().history()
    with provider("fixture-a","ANALYST") as (a,ar),provider("fixture-c","CRITIC",lambda p,r:p.pop("usage")) as (c,cr):
        result=ledger.execute(history,a,c)
    return history["run_ids"],result["review_id"]

class GammaTelemetryTest(unittest.TestCase):
    def test_scoped_readback(self):
        from gamma_ai_telemetry import bind_incident
        from copy import deepcopy
        ids=["RUN-"+x*16 for x in "AB"]
        contexts={}
        refs=[]
        for i,rid in enumerate(ids):
            row=dict(resource="NODE-CI-ROOT",evidence_id="E"+str(i),payload_hash=str(i)*64)
            contexts[rid]=dict(classification="SYNTHETIC_ENTERPRISE_CONTEXT_E1",tenant="synthetic-demo",
                root=row["resource"],run_id=rid,incident_id="INC-"+str(i),timeline=[row],
                tenant_acl_qualified=False,production_authorized=False,operational_decision="DENY")
            refs.append(dict(evidence_id=row["evidence_id"],payload_hash=row["payload_hash"],
                             run_id=rid,incident_id="INC-"+str(i)))
        record=dict(run_ids=ids,action_authorized=False,operational_decision="DENY",
                    decision=dict(run_ids=ids,observed_evidence=refs))
        result=bind_incident(record,ids[0],contexts.__getitem__)
        self.assertEqual(result["proof_scope"]["verified_ids"],["E0"])
        self.assertNotIn("proof_scope",record)
        for key,value in (("tenant","other"),("run_id",ids[0]),("incident_id","other"),("payload_hash","f"*64)):
            altered=deepcopy(record)
            altered["decision"]["observed_evidence"][1][key]=value
            with self.assertRaises(ValueError):bind_incident(altered,ids[0],contexts.__getitem__)
        for key,value in (("tenant","other"),("root","other"),("tenant_acl_qualified",True)):
            altered=deepcopy(contexts)
            altered[ids[0]][key]=value
            with self.assertRaises(ValueError):bind_incident(record,ids[0],altered.__getitem__)
        with self.assertRaises(ValueError):bind_incident(record,"foreign",contexts.__getitem__)

    def test_missing_table_read_only(self):
        with tempfile.TemporaryDirectory() as root:
            clock=EnterpriseClock(root)
            self.assertEqual(snapshot(clock,["RUN-"+"A"*16])["state"],"NO_RECEIPTS")
            with closing(clock.connect()) as db:self.assertIsNone(db.execute("SELECT 1 FROM sqlite_master WHERE name='ai_invocation_reviews'").fetchone())
    def test_scope_and_http(self):
        with tempfile.TemporaryDirectory() as root:
            ledger=InvocationLedger(root)
            ids,review=fixture(ledger)
            self.assertEqual(snapshot(ledger.clock,[ids[0]])["state"],"NO_RECEIPTS")
            with server(enterprise_clock=ledger.clock) as http:
                t=threading.Thread(target=http.serve_forever,daemon=True);t.start()
                base="http://127.0.0.1:%d"%http.server_port
                def post(payload,origin=base):
                    req=Request(base+"/api/v1/ai-telemetry",data=json.dumps(payload).encode(),
                                headers={"Origin":origin,"Content-Type":"application/json"})
                    with urlopen(req,timeout=5) as r:return json.load(r)
                try:
                    d=post({"run_ids":ids})
                    self.assertEqual(d["invocation_count"],2)
                    self.assertEqual(d["reviews"][0]["review_id"],review)
                    self.assertIsNone(d["groups"][1]["total_tokens"])
                    self.assertIsNone(d["groups"][1]["cost"])
                    self.assertEqual(d["groups"][0]["total_tokens"],15)
                    self.assertEqual(d,post({"run_ids":list(reversed(ids))}))
                    for bad in ({"run_ids":ids,"receipts":[]},{"run_ids":[ids[0],ids[0]]}):
                        with self.assertRaises(HTTPError):post(bad)
                    with self.assertRaises(HTTPError):post({"run_ids":ids},"http://foreign.invalid")
                    with closing(ledger.clock.connect()) as db,db:db.execute("UPDATE ai_invocation_reviews SET payload_hash=?",("0"*64,))
                    with self.assertRaises(HTTPError):post({"run_ids":ids})
                finally:http.shutdown();t.join(5)

    def test_decision_readback_exact_scope_and_no_mutation(self):
        with tempfile.TemporaryDirectory() as root:
            clock=EnterpriseClock(root)
            missing="AI-"+"0"*32
            with self.assertRaises(ValueError):decision_snapshot(clock,missing,["RUN-"+"A"*16,"RUN-"+"B"*16])
            with closing(clock.connect()) as db:self.assertIsNone(db.execute("SELECT 1 FROM sqlite_master WHERE name='ai_decision_handoffs'").fetchone())
            ledger=InvocationLedger(root)
            ids,review=fixture(ledger)
            extra=next("RUN-"+x*16 for x in "ABCDEF" if "RUN-"+x*16 not in ids)
            saved=ledger.read_decision(review)
            with server(enterprise_clock=clock) as http:
                thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
                base="http://127.0.0.1:%d"%http.server_port
                def post(payload,origin=base):
                    req=Request(base+"/api/v1/ai-decision",data=json.dumps(payload).encode(),
                                headers={"Origin":origin,"Content-Type":"application/json"})
                    with urlopen(req,timeout=5) as r:return json.load(r)
                try:
                    query={"review_id":review,"run_ids":ids}
                    d=post(query)
                    self.assertEqual(d["decision"],saved["decision"])
                    self.assertEqual(d["decision_sha256"],saved["decision_sha256"])
                    self.assertFalse(d["action_authorized"])
                    self.assertFalse(d["inference_performed"])
                    self.assertEqual(d,post(dict(query,run_ids=list(reversed(ids)))))
                    for bad in (dict(query,run_ids=ids[:1]),dict(query,run_ids=ids+[extra]),
                                dict(query,run_ids=[ids[0],ids[0]]),dict(query,review_id=missing),
                                dict(query,action_authorized=True)):
                        with self.assertRaises(HTTPError):post(bad)
                    with self.assertRaises(HTTPError):post(query,"http://foreign.invalid")
                    self.assertEqual(ledger.read_decision(review),saved)
                    with closing(clock.connect()) as db,db:
                        db.execute("UPDATE ai_decision_handoffs SET payload_hash=?",("0"*64,))
                    with self.assertRaises(HTTPError):post(query)
                finally:http.shutdown();thread.join(5)

if __name__=="__main__":unittest.main()
