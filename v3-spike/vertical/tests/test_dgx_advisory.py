import io
import json
import os
import tempfile
import unittest
from unittest.mock import patch

from ai_runtime import AdvisoryRuntime
from ai_invocation_ledger import InvocationLedger
from dgx_fallback_router import lab_pair
from dgx_advisory import route_hash, validate_call
from dual_model_advisory import DGX_MODEL
from enterprise_context import digest
from enterprise_observation_correlation import review_window
from test_dependency_verify_readback import context, RID
from lab_service_dependency_fixtures import campaign


class RoutedReviews(unittest.TestCase):
    def setUp(self):
        self.root = self.enterContext(tempfile.TemporaryDirectory())
        self.clock = InvocationLedger(self.root).clock
        self.archive = context(campaign("CACHE_CONNECTION_FAILURE"))
        signals = [{"resource": "lab-db", "event_id": "lab-1", "sha256": "a"*64,
                    "enterprise": {"modeled_observation": {
                        "metric": "cpu_utilization", "tick": 1, "value": 99}}}]
        p = dict(classification="SYNTHETIC_MODELED_OBSERVATION_CORRELATION",
                 production_authorized=False, action_authorized=False,
                 incidents_created=False, operational_decision="DENY",
                 signals=signals, through_tick=1, lookback_ticks=1,
                 detection_review=review_window(signals, 1)[0])
        self.projection = dict(p, projection_sha256=digest(p))
        self.calls = []
        self.offline = True
        self.enterContext(patch("dual_model_advisory.build_opener")).return_value.open.side_effect = self.respond

    def runtime(self, profile="qwen35-9b-shared"):
        a, c = lab_pair()
        with patch.dict(os.environ, {"AIOPS_V3_GAMMA_CONTAINER_LAB": "1",
                "AIOPS_V3_GAMMA_DGX_LAB": "1", "AIOPS_V3_GAMMA_DGX_FALLBACK_LAB": "1",
                "AIOPS_V3_GAMMA_DGX_LOCAL_PROFILE": profile}, clear=True):
            return AdvisoryRuntime(self.clock, dict(analyst=a, critic=c))

    def respond(self, req, timeout):
        data = json.loads(req.data)
        model = data["model"]
        self.calls.append((model, timeout))
        if self.offline and model == DGX_MODEL:
            raise TimeoutError
        wire = json.loads(data["messages"][1]["content"])
        c = wire["candidates"][0]
        answer = dict(candidate_id=c["candidate_id"], evidence_ids=c["evidence_ids"],
                      verdict="CHALLENGE_CANDIDATE" if "analyst_selection" in wire else "SELECT_CANDIDATE")
        return io.BytesIO(json.dumps(dict(model=model, choices=[dict(
            finish_reason="stop", message=dict(content=json.dumps(answer)))])).encode())

    def test_shared_breaker_and_replay(self):
        r = self.runtime()
        load = lambda rid: self.archive
        m = r.execute_modeled(lambda: self.projection)
        d = r.execute_dependency(load, RID)
        for out in (m, d["assessment"]):
            self.assertEqual(out["state"], "DISPUTED")
            self.assertFalse(out["model_independence_attested"])
            self.assertEqual(out["operational_decision"], "DENY")
        self.assertEqual(self.calls, [(DGX_MODEL, 60), ("qwen3.5:9b", 120)]*3 + [("qwen3.5:9b", 120)])
        self.assertIsNone(d["assessment"]["invocations"][1]["dgx_attempt"])
        reopened = self.runtime()
        self.assertEqual(reopened.execute_modeled(lambda: self.projection), m)
        self.assertEqual(reopened.execute_dependency(load, RID), d)
        self.assertEqual(reopened.ledger.find_dependency(load, RID, *r.providers, router=reopened.router), d)
        with self.assertRaises(ValueError):
            self.runtime("legacy")
        # Construct a historical fixture only for replay isolation.
        from dgx_fallback_router import DGXFallbackRouter
        legacy = self.runtime()
        legacy.router = DGXFallbackRouter(*lab_pair("legacy"))
        with self.assertRaises(KeyError):
            legacy.ledger.find_dependency(load, RID, *r.providers, router=legacy.router)
        self.assertEqual(len(self.calls), 7)
        self.assertNotEqual(legacy.execute_modeled(lambda: self.projection)["review_id"], m["review_id"])
        receipt = m["invocations"][0]
        with self.assertRaises(ValueError):
            validate_call(receipt, "E30_V2", route_hash("legacy"))
        primary = dict(receipt["dgx_attempt"], status="VALIDATED")
        primary.pop("rejection_code", None)
        with self.assertRaises(ValueError):
            validate_call(dict(receipt, dgx_attempt=primary), "E30_V2", route_hash("qwen35-9b-shared"))

    def test_primary_challenge_is_final(self):
        self.offline = False
        r = self.runtime()
        self.assertEqual(r.execute_modeled(lambda: self.projection)["state"], "DISPUTED")
        self.assertEqual(r.execute_dependency(lambda rid: self.archive, RID)["assessment"]["state"], "DISPUTED")
        self.assertEqual(self.calls, [(DGX_MODEL, 60)]*4)

    def test_invalid_envelope_never_retried(self):
        with patch("dual_model_advisory.build_opener") as opener:
            opener.return_value.open.return_value = io.BytesIO(b"{}")
            out = self.runtime().execute_modeled(lambda: self.projection)
            self.assertEqual(out["invocations"][0]["status"], "REJECTED")
            self.assertEqual(opener.return_value.open.call_count, 1)
