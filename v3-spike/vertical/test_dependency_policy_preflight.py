import tempfile
import unittest
from copy import deepcopy
from unittest.mock import patch
from ai_invocation_ledger import InvocationLedger
from dependency_preaction import PreactionOwner,MAX_AGE_NS
from dependency_policy_preflight import preflight
from policy.lab_autonomy import evaluate_dependency_preflight
from lab_service_dependency_fixtures import DependencyFixture,KINDS
from test_dependency_preaction_review import A,C,fake
from test_dependency_preaction_evidence import context
from test_dependency_verify_readback import RID
from dependency_component_archive import digest

class PolicyPreflightTests(unittest.TestCase):
    def episode(self,ledger,target,mode="agree"):
        owner=PreactionOwner(target);target.inject();receipt=owner.observe();stored={}
        def publish(rows):
            stored["context"]=context(rows)
            return RID
        def read(_):return deepcopy(stored["context"])
        def response(*args,**kwargs):
            answer,inv=fake(*args,**kwargs)
            if mode=="challenge" and args[0]=="CRITIC":answer["verdict"]="CHALLENGE_CANDIDATE"
            if mode=="abstain":answer={"candidate_id":None,"evidence_ids":[],"verdict":"ABSTAIN"}
            return answer,inv
        with patch("dependency_preaction_review.call",side_effect=response):
            record=ledger.execute_preaction(owner,receipt,publish,read,A,C)
        return owner,receipt,record,read

    def test_both_families_current_fault_but_no_grant(self):
        for kind in KINDS:
            with tempfile.TemporaryDirectory() as root,DependencyFixture(kind) as target:
                ledger=InvocationLedger(root)
                owner,receipt,record,read=self.episode(ledger,target)
                result=preflight(ledger,owner,receipt,record["review_id"],RID,read)
                self.assertEqual(result["decision"],"PREFLIGHT_PASSED")
                self.assertEqual(result["max_attempts"],0)
                self.assertIs(result["action_authorized"],False)
                self.assertIs(result["production_authorized"],False)
                self.assertEqual(result["operational_decision"],"DENY")
                self.assertEqual(target.attempts,0)
                self.assertEqual(result["receipt_sha256"],record["receipt_sha256"])

    def test_dispute_and_abstention(self):
        for mode in ("challenge","abstain"):
            with tempfile.TemporaryDirectory() as root,DependencyFixture("CACHE_CONNECTION_FAILURE") as target:
                ledger=InvocationLedger(root)
                owner,receipt,record,read=self.episode(ledger,target,mode)
                result=preflight(ledger,owner,receipt,record["review_id"],RID,read)
                self.assertEqual(result["decision"],"ESCALATE")
                self.assertEqual(result["reason"],"ADVISORY_NOT_SUPPORTED")

    def test_expired_or_restored_owner_and_foreign_run(self):
        with tempfile.TemporaryDirectory() as root,DependencyFixture("BROKER_CONSUMER_FAILURE") as target:
            ledger=InvocationLedger(root)
            owner,receipt,record,read=self.episode(ledger,target)
            rid=record["review_id"]
            self.assertEqual(preflight(ledger,owner,receipt,rid,"RUN-0000000000000002",read)["decision"],"ESCALATE")
            with patch("dependency_preaction.time.monotonic_ns",return_value=owner._fault_ns+MAX_AGE_NS+1):
                self.assertEqual(preflight(ledger,owner,receipt,rid,RID,read)["decision"],"ESCALATE")
            target.restore(target_id=target.target_id)
            self.assertEqual(preflight(ledger,owner,receipt,rid,RID,read)["decision"],"ESCALATE")

    def test_policy_rejects_malformed_snapshot(self):
        with tempfile.TemporaryDirectory() as root,DependencyFixture("CACHE_CONNECTION_FAILURE") as target:
            ledger=InvocationLedger(root)
            owner,receipt,record,read=self.episode(ledger,target)
            snapshot={"record":record,"live":owner.read_for_review(receipt)}
            rid=record["review_id"]
            for mutate in (
                lambda s:s["live"].update(target_id="0"*32),
                lambda s:s["record"].update(action_authorized=True),
                lambda s:s["record"]["binding"]["bindings"]["O003"].update(evidence_id=s["record"]["binding"]["bindings"]["O001"]["evidence_id"]),
                lambda s:s["live"]["fresh_probe"]["samples"][0].update(status="SUCCESS"),
                lambda s:s["record"]["assessment"]["critic"].update(verdict="ABSTAIN"),
            ):
                bad=deepcopy(snapshot);mutate(bad)
                result=evaluate_dependency_preflight(rid,lambda _:bad)
                self.assertEqual(result["decision"],"ESCALATE")
                self.assertEqual(result["max_attempts"],0)
            self.assertEqual(evaluate_dependency_preflight(rid,lambda _:None)["decision"],"ESCALATE")

if __name__=="__main__":
    unittest.main()
