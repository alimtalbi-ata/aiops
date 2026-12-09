"""Private composition joins existing native readers, journal and HTTP target.

Worker transport and Policy are fixtures; no installed runtime claim.
"""
from dataclasses import replace
from contextlib import closing
import unittest
from unittest.mock import patch, Mock
import test_e17_named_http_recovery as donor
from portal.e17_named_owner import compose_episode


class NamedOwnerTests(unittest.TestCase):
    def setUp(self):
        self.f = donor.NamedHTTPRecovery("test_named_http_recovery_and_replay")
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.app = self.f.app
        self.n = self.f.f
        self.post = Mock()
        self.app.inject_fault()

    def compose(self, rid=None):
        return compose_episode(target=self.app,clock=self.f.gate.clock,
            run_id=rid or self.n.rid,incident_id=self.n.iid,evidence=self.f.refs,
            read_context=self.f.read_context,policy_port=18001,post=self.post)

    def test_owner_composition_submits_and_recovers_exact_episode(self):
        with patch("portal.e17_named_owner.simulation_decision",return_value=self.n.fixture.policy):
            episode=self.compose()
            self.n.scope=replace(self.n.scope,target_id=episode.target_id)
            self.n.grant()
            key=episode.decision.request(self.n.fixture.req,episode.run_id)["request_id"]
            receipt=episode.decision.decide(self.n.fixture.req,episode.run_id,key,True)
            approval={k:receipt[k] for k in ("receipt_id","receipt_sha256")}
            action=[]
            def dispatch(host,port,path,body):
                self.assertEqual((host,port,path,body),("worker",815,
                    "/api/v3/lab/e17/start/"+episode.run_id,approval))
                with closing(self.f.gate.clock.connect()) as db:
                    self.assertEqual(db.execute("SELECT state FROM e17_submission_attempts").fetchone(),("UNKNOWN",))
                action.append(self.app.simulate(body["receipt_id"],body["receipt_sha256"],
                                                workflow_id=episode.run_id))
                return 200,{"classification":"V3_E17_PRODUCT_WORKER_SUBMITTED",
                    "workflow_id":episode.run_id,"run_id":episode.run_id,"executor":"temporal",
                    "production_authorized":False}
            self.post.side_effect=dispatch
            self.assertEqual(episode.decision.submit(self.n.fixture.req,episode.run_id,approval)["state"],"SUBMITTED")
            self.assertEqual(episode.decision.submit(self.n.fixture.req,episode.run_id,approval)["disposition"],"ALREADY_ATTEMPTED")
            self.post.assert_called_once()
            self.assertEqual(action[0]["status"],"SIMULATED")
            self.assertEqual(action[0]["binding"]["receipt_sha256"],approval["receipt_sha256"])
            self.assertEqual(self.app.delay,.01)

    def test_unowned_run_refused_before_target_binding(self):
        with self.assertRaises(ValueError):
            self.compose("RUN-"+"0"*16)
        self.assertIsNone(self.app._fence)
        self.post.assert_not_called()
