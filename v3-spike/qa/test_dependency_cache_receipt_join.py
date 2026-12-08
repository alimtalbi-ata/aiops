"""Join real local Verify records to a simulated Temporal receipt; no services."""
from copy import deepcopy
import unittest

from dependency_cache_owner_verify import record_cache_owner_verify
from dependency_cache_receipt_join import EVENTS, join
from dependency_cache_policy_driver import CACHE_RESOURCE
from dependency_component_archive import digest
import test_dependency_cache_owner_verify as fixture


class CacheRecipeJoinTest(unittest.TestCase):
    setUp = fixture.CacheOwnerVerifyTest.setUp
    complete = fixture.CacheOwnerVerifyTest.complete

    def receipts(self, recovered=True):
        action = self.complete()
        if not recovered:
            with self.target.server.state_lock:
                self.target.server.failed = True
        report = record_cache_owner_verify(self.adapter)
        binding = action["binding"]
        source = "e"*40
        handoff = dict(classification="E32_CACHE_POLICY_OWNER_READY_ONLY",source_sha=source,
                       **{k:binding[k] for k in ("run_id","incident_id","review_id","plan_sha256")},
                       resource=CACHE_RESOURCE,target_id=self.target.target_id,window_seconds=10,
                       action_authorized=False,production_authorized=False)
        owner = dict(classification="V3_E32_INDEPENDENT_CACHE_OWNER_ONLY",source_sha=source,
            result="OWNER_WINDOW_CLOSED",scope="OWNER_AND_LOCAL_VERIFY_NOT_WORKFLOW",
            worker_executions=None,temporal_executions=None,production_authorized=False,
            learn_eligible=False,l4_ready=False,local_action_attempts=self.target.attempts,
            model_mode="PINNED_REAL_MODELS",real_model_invocations=2,owner_handoff=handoff,owner_verify=report)
        history = dict(classification="E32_TEMPORAL_SERVER_HISTORY",workflow_id=self.run["run_id"],
                       receipt_sha256=digest(action),history_sha256="b"*64,production_authorized=False,
                       activity_attempt=1,history_event_count=11,event_ids=dict(zip(EVENTS,(1,5,6,9,11))),
                       activity_links=dict(scheduled_event_id=5,completed_scheduled_event_id=5,
                         completed_started_event_id=6,maximum_attempts=1,
                         workflow_type="DependencyAutonomousRecoveryWorkflow",
                         activity_type="v3_dependency_autonomous_restore"))
        driver = dict(classification="E32_CACHE_ACTION_HISTORY_RECIPE_ONLY",source_sha=source,
                **{k:handoff[k] for k in ("run_id","incident_id","review_id","plan_sha256","target_id","resource")},
                admission_id=action["admission_id"],action_sha256=digest(action),
                policy_readback_sha256=action["policy_readback_sha256"],temporal_history=history,
                verify_status="NOT_RUN",production_authorized=False,learn_eligible=False)
        return owner,driver,source

    def test_links_measured_recovery_without_requalifying_package(self):
        proof=join(*self.receipts(),"RECOVERED")
        self.assertEqual(proof["probe_successes"],dict(baseline=5,incident=0,after=5))
        self.assertEqual(proof["run_id"],self.run["run_id"])
        self.assertFalse(proof["signed_installation_qualified"])
        self.assertFalse(proof["canonical_evidence_qualified"])
        self.assertEqual(self.target.attempts,1)

    def test_native_execution_id_reaches_joined_receipt(self):
        owner, driver, source = self.receipts(recovered=False)
        old = join(owner, driver, source, "NOT_RECOVERED")
        self.assertNotIn("temporal_run_id", old)
        native = "11111111-2222-4444-8888-111111111111"
        driver["temporal_history"]["temporal_run_id"] = native
        current = join(owner, driver, source, "NOT_RECOVERED")
        self.assertEqual(current, {**old, "temporal_run_id":native})
        self.assertNotEqual(digest(current), digest(old))
        self.assertEqual(self.target.attempts, 1)
        for malformed in (None, "", self.run["run_id"], native.upper().replace("11","AB",1)):
            with self.subTest(malformed=malformed), self.assertRaisesRegex(ValueError, "native Temporal"):
                driver["temporal_history"]["temporal_run_id"] = malformed
                join(owner, driver, source, "NOT_RECOVERED")

    def test_completed_workflow_cannot_turn_unrecovered_into_recovered(self):
        data=self.receipts(recovered=False)
        self.assertEqual(join(*data,"NOT_RECOVERED")["probe_successes"]["after"],0)
        with self.assertRaises(ValueError):
            join(*data,"RECOVERED")

    def test_rejects_foreign_or_retried_action_and_missing_verify(self):
        a,b,source=self.receipts()
        for key,value in (("run_id","RUN-"+"B"*16),("source_sha","0"*40),
                          ("target_id","0"*32),("plan_sha256","0"*64),("admission_id","LAB-"+"0"*32),
                          ("action_sha256","0"*64)):
            with self.subTest(key=key),self.assertRaises(ValueError):
                join(a,b|{key:value},source,"RECOVERED")
        h=deepcopy(b["temporal_history"])
        h["activity_links"]["maximum_attempts"]=2
        with self.assertRaises(ValueError):
            join(a,b|{"temporal_history":h},source,"RECOVERED")
        with self.assertRaises(ValueError):
            join(a|{"owner_verify":{"status":"NO_COMPLETION_WITNESS","verification":None}},b,source,"RECOVERED")

    def test_rehashed_foreign_verify_receipt_is_not_accepted(self):
        a,b,source=self.receipts()
        restored=a["owner_verify"]["verification"]
        restored["record"]["verification"]["incident_id"]="INC-CI-INGEST-"+"0"*32
        restored["record_sha256"]=digest(restored["record"])
        with self.assertRaises(ValueError):
            join(a,b,source,"RECOVERED")
