from copy import deepcopy
import json
import unittest
from e32_owner_failure_diagnostics import summarize

S="a"*40
R={"classification":"V3_E32_INDEPENDENT_CACHE_OWNER_ONLY","source_sha":S,
   "recipe_expected_verdict":"RECOVERED","production_authorized":False,
   "review_attempts":[{"incident_type":"CACHE_CONNECTION_FAILURE","state":"DISPUTED",
   "invocations":[{"role":"ANALYST","status":"VALIDATED","secret":"DO_NOT_EXPORT"},
                  {"role":"CRITIC","status":"VALIDATED","model_output":"DO_NOT_EXPORT"}]}]}

class Tests(unittest.TestCase):
    def test_exact_dispute(self):
        out=summarize(R,"ValueError: advisory abstention; no intervention","OWNER_STOPPED",S,"RECOVERED")
        self.assertEqual(out["failure_code"],"ADVISORY_ABSTENTION")
        self.assertTrue(out["report_verified"])
        self.assertEqual(out["review_attempts"][0]["state"],"DISPUTED")
        self.assertFalse(out["action_execution_attested"])
        self.assertNotIn("DO_NOT_EXPORT",json.dumps(out))
    def test_missing_and_foreign(self):
        for report in (None,{**R,"source_sha":"b"*40},{**R,"recipe_expected_verdict":"NOT_RECOVERED"},
                       {**R,"owner_handoff":{}},{**R,"production_authorized":True}):
            out=summarize(report,"ValueError: secret-token-123","OWNER_STOPPED",S,"RECOVERED")
            self.assertFalse(out["report_verified"])
            self.assertEqual(out["review_attempts"],[])
            self.assertNotIn("secret-token-123",json.dumps(out))
    def test_timeout_and_bad_role(self):
        out=summarize(None,"","READINESS_TIMEOUT",S,"RECOVERED")
        self.assertEqual(out["reason"],"READINESS_TIMEOUT")
        bad=deepcopy(R);bad["review_attempts"][0]["invocations"][0]["role"]="CRITIC"
        self.assertFalse(summarize(bad,"","OWNER_STOPPED",S,"RECOVERED")["report_verified"])
