"""Only structural validation; no action, Temporal connection or Core write."""
from copy import deepcopy
import unittest

from e33_verify_measurement import bind, digest

RUN = "RUN-" + "A" * 16
TARGET = "a" * 32
UUID = "7b7e2dfc-8e6a-445e-bc84-44db52813a82"
ARGS = {"run_id": RUN, "target_id": TARGET, "temporal_run_id": UUID}

def result(successes):
    effect = {"classification":"N8N_E33_LOCAL_FIXTURE_ACTION_ONLY", "status":"FIXTURE_ACTION_COMPLETED",
              "completed_at":"2026-12-10T19:22:13+00:00", "executed_on_host":False,
              "worker_action_verified":False, "production_authorized":False,
              "args":{"admission_id":"LAB-"+"c"*32,"plan_sha256":"b"*64},
              "binding":{"run_id":RUN, "workflow_id":RUN, "plan_sha256":"b"*64,
                         "lab_action":{"target_id":TARGET}}}
    probe={"observed_at":"2026-12-10T19:22:14Z",
           "samples":[{"status":"SUCCESS" if i < successes else "UNAVAILABLE","elapsed_ns":100}
                      for i in range(5)]}
    back={"classification":"N8N_E33_LOCAL_PHYSICAL_READBACK_ONLY","run_id":RUN,"target_id":TARGET,
          "admission_id":"LAB-"+"c"*32,"action_sha256":digest(effect),"canonical_verify":False,
          "production_authorized":False,"probe":probe,"successes":successes,
          "state":"RECOVERED" if successes==5 else "NOT_RECOVERED"}
    return {"classification":"N8N_E33_TEMPORAL_DISPOSABLE_FIXTURE_ONLY","run_id":RUN,
            "canonical_verify":False,"production_authorized":False,"effect":effect,"readback":back}

class Measurement(unittest.TestCase):
    def test_partial_readback_never_qualifies_as_recovery(self):
        for successes in (0, 3, 5):
            row=result(successes)
            proof=bind(row, **ARGS, persisted_action_sha256=digest(row["effect"]))
            with self.subTest(successes=successes):
                self.assertEqual(proof["measured_successes"], successes)
                self.assertEqual(proof["measured_verdict"], "RECOVERED" if successes==5 else "NOT_RECOVERED")
                self.assertIs(proof["canonical_verify"], False)
                self.assertIs(proof["core_written"], False)

    def test_receipt_must_match_persisted_action_and_actual_samples(self):
        row=result(3)
        for key,val in (("state","RECOVERED"),("successes",5),("action_sha256","d"*64),
                        ("canonical_verify",True),("target_id","d"*32),("probe",None)):
            data=deepcopy(row)
            data["readback"][key]=val
            with self.subTest(key=key), self.assertRaises(ValueError):
                bind(data, **ARGS, persisted_action_sha256=digest(row["effect"]))
        with self.assertRaises(ValueError):
            bind(row, **ARGS, persisted_action_sha256="d"*64)
        with self.assertRaises(ValueError):
            bind(row, **{**ARGS,"temporal_run_id":"not-a-real-uuid"}, persisted_action_sha256=digest(row["effect"]))
