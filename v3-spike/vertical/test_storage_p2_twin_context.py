"""Only the new explicit binding and model handoff; no product actions."""
import unittest
from copy import deepcopy
from datetime import datetime, timezone
from unittest.mock import patch
from enterprise_context import Graph,P
from test_storage_historical_twin import graph_fixture
from storage_p2_twin_context import prepare,review,graph_digest

NOW=datetime(2026,12,12,10,0,tzinfo=timezone.utc)
A={"endpoint":"http://127.0.0.1:19001/v1/chat/completions","model":"analyst-fixture"}
C={"endpoint":"http://127.0.0.1:19002/v1/chat/completions","model":"critic-fixture"}

def inputs():
    core={"run_id":"RUN-2222222222222222","incident_id":"INC-STORAGE-FIXTURE","mode":"DEMO",
          "synthetic":True,"status":"CREATED","scenario_id":"SAN_REPLICATION_LAG","target":"lab-array-01",
          "simulator_instance":"11111111-2222-4444-8888-111111111111","revision":2,
          "sim_run_id":"RUN-1111111111111111","profile":"powermax","input_sha256":"a"*64,"version":1}
    ref={"run_id":core["run_id"],"evidence_id":"EVD-3333333333333333","payload_hash":"b"*64}
    obs={"source":"SYNTHETIC_LAB_STORAGE","run_id":core["run_id"],"incident_id":core["incident_id"],
         "observed_at":"2026-12-12T10:00:00.000Z","target":core["target"],
         "signals":{"replication_link_up":True,"target_within_rpo":False,
                    "replication_lag_seconds":1800,"replication_rpo_seconds":60}}
    r={"classification":"V3_STORAGE_DIAGNOSIS_INPUT_READBACK_ONLY","storage_binding":core,"evidence_ref":ref,
       "model_observations":obs,"twin_asset_binding_verified":False,"model_inference_performed":False,
       "action_authorized":False,"physical_io_verified":False,"production_authorized":False,"root_cause":"UNKNOWN"}
    raw=graph_fixture()
    b={"classification":"RELATED_LAB_STORAGE_CONTEXT_NOT_ASSET_EQUIVALENCE",
       "storage_binding":deepcopy(core),"evidence_ref":deepcopy(ref),
       "reference_root":P+"STORAGE-PAR","topology_sha256":graph_digest(Graph(raw))}
    return r,b,raw

def reply(role,provider,context,timeout_seconds,*,domain):
    assert domain=="MODELED_OBSERVATION_V1"
    assert context["candidates"][0]["threshold"]==61
    assert context["candidates"][0]["sample_values"]==[1800]
    assert "evidence_ref" not in context and "storage_binding" not in context
    value={"candidate_id":"C001","evidence_ids":["O001"],
           "verdict":"SELECT_CANDIDATE" if role=="ANALYST" else "AGREE_CANDIDATE"}
    receipt={"role":role,"model":provider["model"],"prompt_version":"E30_V2",
       "request_bytes":100,"request_count":1,"retry_count":0,"cost":None,"ttft_ms":None,
       "provider_identity_attested":False,"usage_source":"unavailable","prompt_tokens":None,
       "completion_tokens":None,"total_tokens":None,"latency_ms":1,"status":"RECEIVED"}
    return value,receipt

class StorageTwinContextTests(unittest.TestCase):
    def test_explicit_reference_and_threshold(self):
        p=prepare(*inputs(),NOW)
        self.assertEqual(p["exposure"]["potential_exposure"]["applications"],[P+"APP-PAY"])
        self.assertFalse(p["exposure"]["observed_outage_established"])
        self.assertEqual(p["wire"]["candidates"][0]["threshold"],61)
        self.assertFalse(p["target_within_rpo"])
        self.assertEqual(p["root_cause"],"UNKNOWN")

    def test_refuse_unbound_graph_or_evidence(self):
        r,b,g=inputs()
        b["storage_binding"]["revision"]=99
        with self.assertRaises(ValueError):prepare(r,b,g,NOW)
        r,b,g=inputs()
        g["edges"].pop()
        with self.assertRaises(ValueError):prepare(r,b,g,NOW)

    def test_two_mocked_reviews_and_no_call_at_rpo_equality(self):
        with patch("dual_model_advisory.call",side_effect=reply) as invoke:
            out=review(inputs,A,C,clock=lambda:NOW)
            self.assertEqual(invoke.call_count,2)
            self.assertEqual(out["state"],"MODELED_ALERT_REVIEWED")
            self.assertFalse(out["action_authorized"])
            self.assertFalse(out["receipt_persisted"])
        r,b,g=inputs()
        r["model_observations"]["signals"]["replication_lag_seconds"]=60
        with patch("dual_model_advisory.call",side_effect=AssertionError("unexpected call")):
            out=review(lambda:(r,b,g),A,C,clock=lambda:NOW)
            self.assertEqual(out["reason"],"NO_NUMERIC_RPO_CROSSING")
            self.assertEqual(out["invocations"],[])

    def test_changed_context_stops_critic(self):
        r,b,g=inputs()
        count=0
        def load():
            nonlocal count
            count+=1
            if count>=3:
                b["topology_sha256"]="f"*64
            return r,b,g
        with patch("dual_model_advisory.call",side_effect=reply) as invoke:
            out=review(load,A,C,clock=lambda:NOW)
            self.assertEqual(invoke.call_count,1)
            self.assertEqual(out["state"],"UNKNOWN")
            self.assertEqual(out["reason"],"CONTEXT_CHANGED_OR_EXPIRED")

    def test_in_place_binding_change_is_not_hidden_by_aliasing(self):
        r,b,g=inputs()
        count=0
        def load():
            nonlocal count
            count+=1
            if count>=3:
                r["storage_binding"]["version"]=2
                b["storage_binding"]["version"]=2
            return r,b,g
        with patch("dual_model_advisory.call",side_effect=reply) as invoke:
            out=review(load,A,C,clock=lambda:NOW)
            self.assertEqual(invoke.call_count,1)
            self.assertEqual(out["reason"],"CONTEXT_CHANGED_OR_EXPIRED")

    def test_existing_runtime_shares_lock_and_providers(self):
        from ai_runtime import AdvisoryRuntime
        from ai_invocation_ledger import InvocationLedger
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as root:
            ledger=InvocationLedger(root)
            runtime=AdvisoryRuntime(ledger.clock,{"analyst":A,"critic":C})
            with patch("storage_p2_twin_context.review",return_value={"receipt_persisted":False}) as invoke:
                runtime.lock.acquire()
                try:
                    with self.assertRaisesRegex(ValueError,"busy"):
                        runtime.execute_storage(inputs)
                finally:
                    runtime.lock.release()
                invoke.assert_not_called()
                self.assertEqual(runtime.execute_storage(inputs),{"receipt_persisted":False})
                invoke.assert_called_once_with(inputs,A,C,timeout_seconds=60)
            with patch("storage_p2_twin_context.review",side_effect=ValueError("rejected")):
                with self.assertRaisesRegex(ValueError,"rejected"):
                    runtime.execute_storage(inputs)
            self.assertTrue(runtime.lock.acquire(blocking=False))
            runtime.lock.release()
