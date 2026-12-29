"""Actual local HTTP handler and SQLite; trusted-reader/model fixtures."""
from copy import deepcopy
from http.client import HTTPConnection
from pathlib import Path
import json
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"vertical"))
from http_demo import server
from ai_invocation_ledger import InvocationLedger
from enterprise_clock import EnterpriseClock
from autonomous_resolution_memory import catalog_for_run
from lab_enterprise_component_proxies import campaign
from test_enterprise_proxy_ai_review import context,fake,A,C,RID


class ProxyGammaTests(unittest.TestCase):
    def test_readback_without_providers_and_scope_fences(self):
        self.check_archive("NAS_PROTOCOL_UNAVAILABLE", True)

    def test_vcenter_recovered(self):
        self.check_archive("VCENTER_API_DOWN", True)

    def test_vcenter_still_down(self):
        self.check_archive("VCENTER_API_DOWN", False)

    def test_vcenter_critic_abstains(self):
        self.check_archive("VCENTER_API_DOWN", True, abstain=True)

    def check_archive(self, kind, recover, abstain=False):
        ctx=context(campaign(kind, recover=recover))

        def respond(role, *args, **kwargs):
            answer, receipt = fake(role, *args, **kwargs)
            if abstain and role == "CRITIC":
                answer = {"candidate_id":None, "evidence_ids":[], "verdict":"ABSTAIN"}
            return answer, receipt

        def reader(_):
            return deepcopy(ctx)
        with tempfile.TemporaryDirectory() as root:
            ledger=InvocationLedger(root)
            with patch("enterprise_proxy_ai_review.call",side_effect=respond) as invoked:
                saved=ledger.execute_enterprise_proxy(reader,RID,A,C)
            self.assertEqual([x.args[0] for x in invoked.call_args_list], ["ANALYST", "CRITIC"])
            assessment = saved["assessment"]
            self.assertEqual(assessment["incident_type"], kind)
            self.assertEqual(assessment["component_verdict"], "RECOVERED" if recover else "NOT_RECOVERED")
            self.assertEqual(assessment["state"], "UNKNOWN" if abstain else "OBSERVATION_SUPPORTED")
            self.assertEqual(assessment["root_cause"], "UNKNOWN")
            self.assertEqual(assessment["operational_decision"], "DENY")
            for key in ("learn_eligible", "action_authorized", "production_authorized", "causality_established"):
                self.assertIs(assessment[key], False)
            refs = sorted(x["evidence_id"] for x in ctx[1]["evidence"])
            self.assertEqual(len(set(refs)), 4)
            self.assertEqual(assessment["analyst"]["evidence_ids"], refs)
            if not abstain:
                self.assertEqual(assessment["critic"]["evidence_ids"], refs)
            self.assertEqual(catalog_for_run(ledger.clock, RID)["cases"], [])
            with server(core_config=(18110,"a"*64,RID),
                        context_config=(18111,18112,ctx[1]["root"],ctx[0]["run"]["incident_id"]),
                        enterprise_clock=ledger.clock) as http:
                t=threading.Thread(target=http.serve_forever,daemon=True);t.start()
                def post(payload,origin=None,host=None,path="/api/v1/enterprise-proxy/ai-readback"):
                    c=HTTPConnection("127.0.0.1",http.server_port,timeout=5)
                    try:
                        headers={"Content-Type":"application/json","Origin":origin or f"http://127.0.0.1:{http.server_port}"}
                        if host:headers["Host"]=host
                        c.request("POST",path,json.dumps(payload),headers)
                        response=c.getresponse()
                        return response.status,json.loads(response.read())
                    finally:c.close()
                try:
                    self.assertIsNone(http.ai_runtime)
                    with patch("http_demo.dynamic_context",side_effect=lambda *a,**k:reader(a[2])) as load,patch("enterprise_proxy_ai_review.call") as calls:
                        status,body=post({"run_id":RID})
                        self.assertEqual(status,200)
                        self.assertEqual(body["review_id"],saved["review_id"])
                        self.assertEqual(body["assessment"],saved["assessment"])
                        self.assertIs(body["inference_performed"],False)
                        self.assertIs(body["historical_only"],True)
                        self.assertEqual(post({"run_id":RID,"review_id":saved["review_id"]}),(200,body))
                        for payload in ({"run_id":RID,"review_id":"EAI-"+"f"*32},
                                        {"run_id":"RUN-0000000000000002"},{"run_id":RID,"execute":True}):
                            self.assertEqual(post(payload)[0],503)
                        self.assertEqual(post({"run_id":RID},origin="http://foreign.invalid")[0],503)
                        self.assertEqual(post({"run_id":RID},host="foreign.invalid")[0],503)
                        self.assertEqual(post({"run_id":RID},path="/api/v1/enterprise-proxy/ai-review")[0],404)
                        calls.assert_not_called()
                        self.assertEqual(catalog_for_run(ledger.clock, RID)["cases"], [])
                        self.assertGreater(load.call_count,0)
                finally:http.shutdown();t.join(2)

    def test_missing_table_is_not_created(self):
        from contextlib import closing
        with tempfile.TemporaryDirectory() as root:
            clock=EnterpriseClock(root)
            with self.assertRaises(KeyError):
                InvocationLedger.enterprise_proxy_snapshot(clock,lambda _:None,RID)
            with closing(clock.connect()) as db:
                self.assertIsNone(db.execute("SELECT 1 FROM sqlite_master WHERE name='ai_enterprise_proxy_reviews'").fetchone())


if __name__=="__main__":
    unittest.main()
