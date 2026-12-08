"""Cross-contract tests with the SQLite Policy journal and a synthetic owner."""
from copy import deepcopy
from datetime import datetime, timezone
import unittest

from policy import test_e32_cache_admission as journal_tests
from policy.lab_autonomy import digest
from worker.v3_e32_policy_transport import execute_e32_policy_transport, OWNER_PREFIX


class E32WorkerTransportTest(unittest.TestCase):
    setUp = journal_tests.E32CacheJournalTest.setUp
    connect = journal_tests.E32CacheJournalTest.connect
    owner = journal_tests.E32CacheJournalTest.owner
    journal = journal_tests.E32CacheJournalTest.journal

    def execute_case(self, mode="normal"):
        j=self.journal()
        self.grant=j.issue(self.review)
        self.writes=[]
        self.receipt=None
        self.consumed=None
        self.prepared=self.packet["prepared"]
        args=dict(self.grant,review_id=self.review,plan_sha256=digest(self.prepared))
        aid=args["admission_id"]

        def consume(body):
            self.writes.append("policy")
            if mode=="consume_timeout":
                j.consume(**body)
                raise TimeoutError("ambiguous response")
            self.consumed=j.consume(**body)
            if mode=="foreign_policy":
                out=deepcopy(self.consumed);out["binding"]["lab_action"]["target_id"]="0"*32
                return out
            return self.consumed

        def owner_request(method,path,body):
            if (method,path)==("GET",OWNER_PREFIX+"plan/"+aid):
                p=deepcopy(self.prepared)
                if mode=="foreign_plan":
                    p["target_id"]="0"*32
                return dict(prepared=p,incident_type="CACHE_CONNECTION_FAILURE",
                            admission_sha256=args["admission_sha256"])
            if (method,path)==("POST",OWNER_PREFIX+"restore"):
                self.writes.append("owner")
                self.assertEqual(body,dict(args,workflow_id=self.rid))
                self.assertIsNotNone(j.read(aid)["consumed_at"])
                if mode=="owner_timeout":
                    raise TimeoutError("ambiguous action response")
                self.receipt=dict(args,classification="SYNTHETIC_E32_LOCAL_FIXTURE_ACTION",
                    status="FIXTURE_ACTION_COMPLETED",binding=self.consumed["binding"],
                    policy_readback_sha256=digest(self.consumed),consumed_at=self.consumed["consumed_at"],
                    completed_at=datetime.now(timezone.utc).isoformat(),worker_action_verified=False,
                    learn_eligible=False,production_authorized=False,executed_on_host=False,operational_decision="DENY")
                return deepcopy(self.receipt)
            self.assertEqual((method,path),("GET",OWNER_PREFIX+"receipt/"+aid))
            if mode=="missing_receipt":
                raise ValueError("no persisted receipt")
            return deepcopy(self.receipt)

        return execute_e32_policy_transport(self.rid,args,lambda _:deepcopy(self.run),
                                            owner_request,consume)

    def test_consumes_independent_policy_once_before_one_owner_request(self):
        self.assertEqual(self.execute_case(),self.receipt)
        self.assertEqual(self.writes,["policy","owner"])

    def test_foreign_plan_never_consumes(self):
        with self.assertRaises(ValueError):
            self.execute_case("foreign_plan")
        self.assertEqual(self.writes,[])

    def test_foreign_policy_receipt_never_contacts_action(self):
        with self.assertRaises(ValueError):
            self.execute_case("foreign_policy")
        self.assertEqual(self.writes,["policy"])

    def test_ambiguous_policy_response_is_terminal_without_action(self):
        with self.assertRaises(TimeoutError):
            self.execute_case("consume_timeout")
        self.assertEqual(self.writes,["policy"])

    def test_ambiguous_owner_response_is_never_retried(self):
        with self.assertRaises(TimeoutError):
            self.execute_case("owner_timeout")
        self.assertEqual(self.writes,["policy","owner"])

    def test_unpersisted_action_cannot_claim_completion(self):
        with self.assertRaises(ValueError):
            self.execute_case("missing_receipt")
        self.assertEqual(self.writes,["policy","owner"])
