"""One strict review boundary, exercised without calling real providers or Evidence."""
from contextlib import nullcontext
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch, sentinel

from ai_invocation_ledger import InvocationLedger
from enterprise_proxy_guarded_publication import GuardedEnterpriseProxyPublisher

RUN="RUN-0011223344556677"
ANALYST={"endpoint":"http://127.0.0.1:18114/v1/chat/completions","model":"test-analyst"}
CRITIC={"endpoint":"http://127.0.0.1:18115/v1/chat/completions","model":"test-critic"}

def call(role, model, status="VALIDATED", retry_count=0):
    return {"role":role,"model":model,"status":status,"retry_count":retry_count}


class PublishBoundary(Exception):
    pass


class StrictPairPublicationTest(unittest.TestCase):
    def setUp(self):
        directory=TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.ledger=InvocationLedger(directory.name)
        self.guard=object.__new__(GuardedEnterpriseProxyPublisher)
        from enterprise_proxy_archive import ROOTS
        object.__setattr__(self.guard,"scope",("synthetic-demo",ROOTS["VCENTER_API_DOWN"],"COLLECTOR-n8n-proxy"))
        self.a=call("ANALYST","test-analyst")
        self.c=call("CRITIC","test-critic")

    def exercise(self, calls, passes, **options):
        record={"review_bundle":{"review":{"invocations":calls}}}
        with patch("n8n_measured_handoff.read_admission",return_value={"family":"VCENTER_API_DOWN"}), \
             patch("n8n_measured_handoff.open_review_handoff",return_value=nullcontext(
                 (sentinel.owner,sentinel.receipt,record["review_bundle"],record))), \
             patch.object(self.ledger,"_reserve_n8n_review",return_value=("incident","hash")), \
             patch.object(self.ledger,"_complete_n8n_review") as complete, \
             patch("n8n_guarded_evidence.publish_existing_run",side_effect=PublishBoundary) as publish:
            if passes:
                with self.assertRaises(PublishBoundary):
                    self.ledger.execute_n8n_review_with_evidence(18110,"token",RUN,ANALYST,CRITIC,
                        guard=self.guard,evidence_port=18112,**options)
                publish.assert_called_once()
            else:
                with self.assertRaisesRegex(ValueError,"dual model validation required"):
                    self.ledger.execute_n8n_review_with_evidence(18110,"token",RUN,ANALYST,CRITIC,
                        guard=self.guard,evidence_port=18112,**options)
                publish.assert_not_called()
            complete.assert_called_once_with(record,RUN,"incident","hash")

    def test_strict_valid_pair_reaches_original_guard(self):
        self.exercise([self.a,self.c],True,require_full_pair=True)

    def test_strict_invalid_pairs_preserve_review_but_never_publish(self):
        for calls in ([self.a], [self.a,{**self.c,"status":"REJECTED"}],
                      [self.a,{**self.c,"model":"other"}],
                      [self.a,{**self.c,"retry_count":1}]):
            with self.subTest(calls=calls):
                self.exercise(calls,False,require_full_pair=True)

    def test_legacy_call_has_original_behavior(self):
        self.exercise([self.a],True)
