"""Candidate change projection: synthetic trusted-reader fixture only."""
from copy import deepcopy
import unittest
from recovery_verify import digest
from test_recovery_verify_contract import fixture, ORIGINAL, COMPARISON
from verified_synthetic_change import prepare


class SyntheticChangeTests(unittest.TestCase):
    def readers(self, value=10):
        args, contexts, receipt = fixture(value)
        envelope={"classification":"V3_E17_WORKER_RECEIPT_READBACK",
                  "run_id":ORIGINAL,"action_receipt":receipt,
                  "action_receipt_sha256":digest(receipt),"history_events":8,
                  "activities_completed":1,"operational_decision":"DENY",
                  "production_authorized":False,"core_business_stages_qualified":False}
        return contexts,envelope

    def project(self, contexts, envelope):
        return prepare(read_context=lambda rid:deepcopy(contexts[rid]),
                       read_receipt=lambda rid:deepcopy(envelope),
                       original_run_id=ORIGINAL,comparison_run_id=COMPARISON)

    def test_completed_simulation_never_claims_business_recovery(self):
        for value,status in ((10,"RECOVERED"),(120,"NOT_RECOVERED")):
            contexts,envelope=self.readers(value)
            row=self.project(contexts,envelope)
            self.assertEqual(row[3],"COMPLETED")
            self.assertIsNone(row[4])
            self.assertEqual(row[1],envelope["action_receipt"]["receipt_id"])
            self.assertEqual(row[9]["verification"]["status"],status)
            self.assertFalse(row[9]["executed_on_host"])
            self.assertFalse(row[9]["production_authorized"])
            self.assertEqual(row[9]["operational_decision"],"DENY")
            self.assertEqual(row,self.project(contexts,envelope))

    def test_invalid_or_unstable_worker_receipt_refused(self):
        contexts,envelope=self.readers()
        for key,value in (("production_authorized",True),("activities_completed",2),("action_receipt_sha256","0"*64)):
            mutated=deepcopy(envelope)
            mutated[key]=value
            with self.assertRaises(ValueError):
                self.project(contexts,mutated)
        calls=0
        def reader(rid):
            nonlocal calls
            calls+=1
            copy=deepcopy(envelope)
            if calls>1: copy["history_events"]=9
            return copy
        with self.assertRaisesRegex(ValueError,"changed"):
            prepare(read_context=lambda rid:deepcopy(contexts[rid]),read_receipt=reader,
                    original_run_id=ORIGINAL,comparison_run_id=COMPARISON)
