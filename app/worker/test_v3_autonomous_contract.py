import unittest
from copy import deepcopy
from worker.v3_autonomous_contract import validate_admission,validate_result

A={"admission_id":"LAB-"+"a"*32,"admission_sha256":"b"*64,
   "review_id":"AI-"+"c"*32,"plan_sha256":"d"*64}
R={"run_id":"RUN-"+"A"*16,"incident_id":"INC-CI-INGEST-"+"a"*32,
   "mode":"DEMO","scenario_id":"CI-INGEST","status":"CREATED"}
def receipt():
    return {**A,"classification":"SYNTHETIC_LAB_AUTONOMOUS_ACTION_RECEIPT",
       "status":"SIMULATED","receipt_id":"ACT-"+"e"*32,
       "consumed_at":"2026-01-01T10:00:00+00:00","completed_at":"2026-01-01T10:00:01+00:00",
       "production_authorized":False,"operational_decision":"DENY","executed_on_host":False,
       "binding":{"review_id":A["review_id"],"plan_sha256":A["plan_sha256"],"run_id":R["run_id"],
          "workflow_id":R["run_id"],"incident_id":R["incident_id"],"context_sha256":"f"*64,
          "rule":"E17_LAB_RESET_V1","max_attempts":1,
          "lab_action":{"action":"RESET_LAB_HTTP_DELAY","resource":"NODE-CI-ROOT","target_id":"f"*32}}}
class ContractTest(unittest.TestCase):
    def test_valid(self):
        validate_result(receipt(),R,A)
    def test_no_hitl_or_command(self):
        for v in ({"receipt_id":"HITL-"+"a"*32,"receipt_sha256":"b"*64},dict(A,command="other"),
                  dict(A,admission_id="HITL-"+"a"*32)):
            with self.assertRaises(ValueError):validate_admission(v)
    def test_foreign_identity(self):
        for k,v in (("workflow_id","RUN-"+"B"*16),("plan_sha256","0"*64),("max_attempts",True)):
            r=receipt();r["binding"][k]=v
            with self.assertRaises(ValueError):validate_result(r,R,A)
    def test_no_live(self):
        with self.assertRaises(ValueError):validate_result(receipt(),dict(R,mode="LIVE"),A)
    def test_scope_and_time(self):
        r=receipt();r["binding"]["lab_action"]["resource"]="NODE-CI-OTHER"
        with self.assertRaises(ValueError):validate_result(r,R,A)
        r=receipt();r["completed_at"]="2026-01-01T10:01:01+00:00"
        with self.assertRaises(ValueError):validate_result(r,R,A)
    def test_no_host_or_production(self):
        for k,v in (("executed_on_host",True),("production_authorized",True),("operational_decision","ALLOW")):
            r=receipt();r[k]=v
            with self.assertRaises(ValueError):validate_result(r,R,A)
if __name__=="__main__":unittest.main()
