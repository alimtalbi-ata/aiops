from copy import deepcopy
from unittest import TestCase
from storage_gamma_history_capture import pins,SOURCE

RID="RUN-"+"A"*16
def fixture():
    return {"classification":"V3_STORAGE_SIGNED_PERSISTED_REVIEW_ONLY","source_sha":SOURCE,
            "journal_result":"PASS","history_export_result":"PASS","model_pair_result":"PASS",
            "review_state":"DISPUTED","historical_only":True,"root_cause":"UNKNOWN","operational_decision":"DENY",
            "physical_io_verified":False,"production_authorized":False,"action_authorized":False,
            "live_freshness_attested":False,"run_id":RID,
            "evidence_ref":{"run_id":RID,"evidence_id":"EVD-"+"B"*16,"payload_hash":"a"*64},
            "record_sha256":"b"*64,"topology_sha256":"c"*64,
            "invocations":[{"role":r,"status":"VALIDATED"} for r in ("ANALYST","CRITIC")]}
class Tests(TestCase):
    def test_exact_history_identity(self):
        p=fixture();self.assertEqual(pins(p),(RID,p["evidence_ref"]))
    def test_reject_foreign_or_unqualified(self):
        for k,v in (("source_sha","x"),("record_sha256","x"),("action_authorized",True),
                    ("journal_result","FAIL"),("historical_only",False),("review_state","UNKNOWN"),
                    ("invocations",[])):
            p=fixture();p[k]=v
            with self.assertRaises(ValueError):pins(p)
        p=fixture();p["evidence_ref"]["run_id"]="RUN-"+"C"*16
        with self.assertRaises(ValueError):pins(p)
    def test_incomplete_is_not_pair_pass(self):
        p=fixture();p.update(model_pair_result="INCOMPLETE",review_state="UNKNOWN",invocations=[])
        self.assertEqual(pins(p)[0],RID)
