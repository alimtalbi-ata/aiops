from tempfile import TemporaryDirectory
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
from datetime import datetime,timezone,timedelta
from test_storage_p2_ledger import fresh
from storage_p2_twin_context import prepare
from storage_signed_persisted_review import run_review,SOURCE

DAEMON="a"*8+"-aaaa-aaaa-aaaa-"+"a"*12

def fixture():
    r,b,g=fresh()
    r["model_observations"]["signals"]["replication_rpo_seconds"]=300
    p=prepare(r,b,g,datetime.now(timezone.utc))
    j={"classification":"V3_STORAGE_SIGNED_NATIVE_CONTEXT_JOIN_ONLY","result":"PASS","source_sha":SOURCE,
       "receiver_daemon":DAEMON,"run_id":p["run_id"],"incident_id":p["incident_id"],"evidence_ref":p["evidence_ref"],
       "topology_sha256":p["topology_sha256"],"potential_exposure":p["exposure"]["potential_exposure"],
       "simulator_fixture_only":True,"physical_io_verified":False,"production_authorized":False,
       "action_authorized":False,"model_inference_performed":False,"root_cause":"UNKNOWN",
       "replication_lag_seconds":1800,"rpo_seconds":300,"replication_link_up":True,"target_within_rpo":False,
       "counts":{"runs":1,"incidents":1,"evidence":1,"run_events":1,"gates":0,"execution_receipts":0}}
    return j,(r,b,g)
def reply(role,provider,context,timeout_seconds,*,domain):
    v={"candidate_id":"C001","evidence_ids":["O001"],
       "verdict":"SELECT_CANDIDATE" if role=="ANALYST" else "CHALLENGE_CANDIDATE"}
    receipt={"role":role,"model":provider["model"],"prompt_version":"E30_V2",
       "request_bytes":100,"request_count":1,"retry_count":0,"cost":None,"ttft_ms":None,
       "provider_identity_attested":False,"usage_source":"unavailable","prompt_tokens":None,
       "completion_tokens":None,"total_tokens":None,"latency_ms":1,"status":"RECEIVED"}
    return v,receipt

def fake_attest(port,model,digest):
    return {"model":model,"manifest_sha256":digest,"expected_digest":digest,
            "full_digest_preconfigured":True,"engine_version":"0.11.4"}

class Tests(TestCase):
    def test_persist_dispute_and_export_without_replay(self):
        j,data=fixture()
        with TemporaryDirectory() as root, patch("storage_signed_persisted_review.attest",side_effect=fake_attest), patch("dual_model_advisory.call",side_effect=reply) as invoke:
            result=run_review(Path(root),j,lambda:data,DAEMON,lambda:True)
            self.assertEqual((result["journal_result"],result["history_export_result"],result["model_pair_result"],result["review_state"]),("PASS","PASS","PASS","DISPUTED"))
            self.assertEqual(invoke.call_count,2)
            self.assertFalse(result["action_authorized"])
            with self.assertRaises(FileExistsError):run_review(Path(root),j,lambda:data,DAEMON,lambda:True)
            self.assertEqual(invoke.call_count,2)
    def test_foreign_join_rejected_without_inference(self):
        j,data=fixture();j["evidence_ref"]={**j["evidence_ref"],"payload_hash":"f"*64}
        with TemporaryDirectory() as root, patch("storage_signed_persisted_review.attest",side_effect=fake_attest), patch("dual_model_advisory.call") as invoke:
            with self.assertRaises(ValueError):run_review(Path(root),j,lambda:data,DAEMON,lambda:True)
            invoke.assert_not_called()
    def test_expiry_preserves_incomplete_not_model_pass(self):
        j,data=fixture()
        def expire(role,*args,**kwargs):
            result=reply(role,*args,**kwargs)
            data[0]["model_observations"]["observed_at"]=(datetime.now(timezone.utc)-timedelta(seconds=61)).isoformat(timespec="milliseconds").replace("+00:00","Z")
            return result
        with TemporaryDirectory() as root, patch("storage_signed_persisted_review.attest",side_effect=fake_attest), patch("dual_model_advisory.call",side_effect=expire) as invoke:
            result=run_review(Path(root),j,lambda:data,DAEMON,lambda:True)
            self.assertEqual(result["journal_result"],"PASS")
            self.assertEqual(result["model_pair_result"],"INCOMPLETE")
            self.assertEqual(result["reason"],"CONTEXT_CHANGED_OR_EXPIRED")
            self.assertEqual(invoke.call_count,1)
