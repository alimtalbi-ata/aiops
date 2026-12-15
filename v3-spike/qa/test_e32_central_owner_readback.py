"""Isolated synthetic SQLite fixture; no probes, model, workflow or Policy calls."""
from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib
import json
import sqlite3
import unittest
from dependency_cache_owner_attempts import CacheOwnerAttempts
from dependency_cache_durable_readback import DB, durable_owner_readback
from dependency_component_archive import digest
from worker.v3_autonomous_contract import DEPENDENCY_PROFILE, DEPENDENCY_SCOPES

KIND="CACHE_CONNECTION_FAILURE"
RESOURCE=DEPENDENCY_SCOPES[KIND][1]
SOURCE="e"*40
PIN="11111111-2222-4444-8888-111111111111"


class CentralOwnerReadback(unittest.TestCase):
    def setUp(self):
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path=Path(temp.name)/DB

    def seed(self, recovered):
        run={"run_id":"RUN-"+"A"*16,"incident_id":"INC-CI-INGEST-"+"b"*32,
             "mode":"DEMO","scenario_id":"CI-INGEST","status":"CREATED"}
        prepared={"classification":"E32_PRIVATE_ADMISSION_INPUT_ONLY","review_id":"PAI-"+"c"*32,
                  "run_id":run["run_id"],"incident_id":run["incident_id"],"target_id":"d"*32,
                  "binding_sha256":"a"*64,"receipt_sha256":"b"*64,"observation_sha256":"c"*64,
                  "deadline_monotonic_ns":1,"max_attempts":0,"action_authorized":False,
                  "production_authorized":False,"operational_decision":"DENY"}
        args={"admission_id":"LAB-"+"a"*32,"admission_sha256":"b"*64,
              "review_id":prepared["review_id"],"plan_sha256":digest(prepared)}
        binding={"review_id":args["review_id"],"run_id":run["run_id"],"incident_id":run["incident_id"],
                 "workflow_id":run["run_id"],"plan_sha256":args["plan_sha256"],
                 "context_sha256":prepared["binding_sha256"],"review_receipt_sha256":prepared["receipt_sha256"],
                 "observation_sha256":prepared["observation_sha256"],"deadline_monotonic_ns":1,
                 "lab_action":{"action":DEPENDENCY_SCOPES[KIND][0],"resource":RESOURCE,"target_id":prepared["target_id"]},
                 "rule":DEPENDENCY_PROFILE,"profile":DEPENDENCY_PROFILE,"incident_type":KIND,"max_attempts":1}
        consumed={"classification":"LAB_POLICY_ADMISSION_CONSUMED","admission_id":args["admission_id"],
                  "admission_sha256":args["admission_sha256"],"binding":binding,
                  "consumed_at":"2026-01-01T10:00:00+00:00","execution_status":"NOT_EXECUTED",
                  "production_authorized":False,"operational_decision":"DENY","executed_on_host":False}
        action={**args,"classification":"SYNTHETIC_E32_LOCAL_FIXTURE_ACTION",
                "status":"FIXTURE_ACTION_COMPLETED","binding":binding,"policy_readback_sha256":digest(consumed),
                "consumed_at":consumed["consumed_at"],"completed_at":"2026-01-01T10:00:01+00:00",
                "worker_action_verified":False,"learn_eligible":False,"production_authorized":False,
                "executed_on_host":False,"operational_decision":"DENY"}
        journal=CacheOwnerAttempts(self.path)
        journal.reserve(run,args,consumed,prepared,temporal_run_id=PIN)
        self.assertEqual(journal.complete(run,args,consumed,prepared,action),action)
        def probe(n):
            return {"samples":[{"status":"SUCCESS" if i<n else "UNAVAILABLE","elapsed_ns":1} for i in range(5)],
                    "successes":n,"failures":5-n}
        after=5 if recovered else 0
        verdict="RECOVERED" if recovered else "NOT_RECOVERED"
        verify={"classification":"SYNTHETIC_E32_LOCAL_FIXTURE_VERIFY","incident_type":KIND,
                "run_id":run["run_id"],"incident_id":run["incident_id"],"review_id":args["review_id"],
                "admission_id":args["admission_id"],"target_id":prepared["target_id"],
                "observation_sha256":prepared["observation_sha256"],"action_receipt_sha256":digest(action),
                "fresh_post_action_observation":True,"production_authorized":False,"action_authorized":False,
                "worker_action_verified":False,"causality_established":False,"learn_eligible":False,
                "operational_decision":"DENY","component_verdict":verdict,
                "measurements":{"baseline":probe(5),"incident":probe(0),"after":probe(after)}}
        record={"classification":"SYNTHETIC_E32_LOCAL_VERIFY_RECORD","recorded_at":"2026-01-01T10:00:02+00:00",
                "verification":verify,"production_authorized":False,"learn_eligible":False}
        raw=json.dumps(record,sort_keys=True,separators=(",",":"),allow_nan=False)
        # Seed the existing Verify journal format directly; no fabricated live witness.
        with sqlite3.connect(self.path) as db:
            db.execute("CREATE TABLE e32_cache_owner_verify (admission_id TEXT PRIMARY KEY NOT NULL, payload TEXT NOT NULL, payload_digest TEXT NOT NULL)")
            db.execute("INSERT INTO e32_cache_owner_verify VALUES (?,?,?)",(args["admission_id"],raw,digest(record)))
        return {"classification":"E32_CACHE_RECIPE_RECEIPTS_JOINED_ONLY","source_sha":SOURCE,
                "resource":RESOURCE,"component_verdict":verdict,"production_authorized":False,
                "learn_eligible":False,"canonical_evidence_qualified":False,"signed_installation_qualified":False,
                "admission_id":args["admission_id"],"action_sha256":digest(action),
                "policy_readback_sha256":digest(consumed),"temporal_history_sha256":"f"*64,
                "verify_record_sha256":digest(record),"plan_sha256":args["plan_sha256"],
                "run_id":run["run_id"],"incident_id":run["incident_id"],"review_id":args["review_id"],
                "target_id":prepared["target_id"],"probe_successes":{"baseline":5,"incident":0,"after":after},
                "temporal_run_id":PIN}

    def check(self,recovered):
        joined=self.seed(recovered)
        before=hashlib.sha256(self.path.read_bytes()).hexdigest()
        result=durable_owner_readback(joined,self.path,SOURCE,expected_temporal_run_id=PIN)
        self.assertEqual(result["component_verdict"],joined["component_verdict"])
        self.assertEqual(result["temporal_run_id"],PIN)
        self.assertEqual(result["probe_successes"],joined["probe_successes"])
        self.assertEqual([result[k] for k in ("new_probes","new_inferences","new_actions")],[0,0,0])
        self.assertEqual(hashlib.sha256(self.path.read_bytes()).hexdigest(),before)
        for mutation in ({"temporal_run_id":"99999999-2222-4444-8888-111111111111"},
                         {"run_id":"RUN-"+"B"*16},{"verify_record_sha256":"0"*64}):
            with self.subTest(mutation=mutation),self.assertRaises(ValueError):
                durable_owner_readback(joined|mutation,self.path,SOURCE,expected_temporal_run_id=PIN)
        with sqlite3.connect(self.path) as db:
            db.execute("DELETE FROM e32_cache_owner_temporal_pin")
        with self.assertRaises(ValueError):
            durable_owner_readback(joined,self.path,SOURCE,expected_temporal_run_id=PIN)

    def test_recovered_readonly(self):
        self.check(True)

    def test_not_recovered_readonly(self):
        self.check(False)
