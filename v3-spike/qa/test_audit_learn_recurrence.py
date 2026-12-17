import unittest
from copy import deepcopy
from enterprise_context import digest
from audit_learn_recurrence import audit

def fixture():
    cases=[];recurrences=[]
    for i,kind in enumerate(("CPU_SATURATION","DISK_CAPACITY","DB_CONNECTION_SATURATION")):
        old={"case_id":"LEARN-"+str(i),"source_run_id":"old"+str(i),"comparison_run_id":"cmp"+str(i),"refresh_run_id":"fresh"+str(i),"scope":kind}
        ref={"citation_id":"REF-"+str(i),"reference_id":old["case_id"],"sha256":digest(old),"run_id":old["source_run_id"],"resource":kind,"observed_evidence":False}
        cases.append({"incident_type":kind,"status":"RECOVERED","original_run_id":old["source_run_id"],
            "learn":{"case_id":old["case_id"],"case_sha256":digest(old),"record":old}})
        rid="new"+str(i);review_id="review"+str(i);ctx="a"*64
        record={"review_id":review_id,"run_ids":[rid],"context_sha256":ctx,
                "invocations":[{"role":"ANALYST","status":"VALIDATED"},{"role":"CRITIC","status":"VALIDATED"}]}
        decision={"review_id":review_id,"receipt_sha256":digest(record),"context_sha256":ctx,
                  "production_authorized":False,"action_authorized":False,"observed_evidence":[],
                  "analyst":{"reference_ids":[ref["citation_id"]]},"critic":{"reference_ids":[]}}
        review={"review_id":review_id,"receipt":{"record":record,"receipt_sha256":digest(record)},
                "handoff":{"decision":decision,"decision_sha256":digest(decision)},
                "learned_context":{"references":[ref],"context_sha256":ctx,
                    "model_reviews":{"ANALYST":{ref["citation_id"]:"APPLICABLE_CHECK"},"CRITIC":{ref["citation_id"]:"UNCERTAIN"}}}}
        recurrences.append({"incident_type":kind,"status":"ADVISORY_ONLY","original_run_id":rid,
                            "worker_submissions":0,"action_attempts":0,"workflow_readback":"NOT_FOUND","review":review})
    return {"source_sha":"sha","classification":"V3_CAPACITY_REAL_AI_CAMPAIGN","production_authorized":False,"cases":cases,"recurrences":recurrences}

class AuditTest(unittest.TestCase):
    def test_counts_are_not_recovery(self):
        result=audit(fixture(),"sha")
        self.assertEqual((result["retrieved"],result["applicable"],result["uncertain"],result["both_models_applicable"]),(3,3,3,0))
    def test_forgery_and_unsafe_recurrence(self):
        for mutate in (lambda r:r["recurrences"][0].update(action_attempts=1),
                       lambda r:r["recurrences"][0]["review"]["learned_context"]["references"][0].update(observed_evidence=True),
                       lambda r:r["recurrences"][0]["review"]["learned_context"]["model_reviews"]["CRITIC"].update({"REF-0":"APPLICABLE_CHECK"})):
            r=fixture();mutate(r)
            with self.assertRaises(ValueError):audit(r,"sha")
    def test_unreviewed_not_applicable(self):
        r=fixture();r["recurrences"][0]["review"]["learned_context"]["model_reviews"].pop("CRITIC")
        result=audit(r,"sha");self.assertEqual(result["unreviewed"],1)
        self.assertEqual(result["uncertain"],2)

if __name__=="__main__":unittest.main()
