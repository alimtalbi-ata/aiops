import unittest
from copy import deepcopy
from worker.v3_autonomous_contract import (validate_admission,validate_result,validate_capacity_result,
    CAPACITY_PROFILE,CAPACITY_RULE,CAPACITY_SCOPES)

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
class CapacityContractTest(unittest.TestCase):
    def pair(self,kind):
        import hashlib,json
        action,resource=CAPACITY_SCOPES[kind]
        b={**receipt()["binding"],"profile":CAPACITY_PROFILE,"rule":CAPACITY_RULE,
            "incident_type":kind,"lab_action":{"action":action,"resource":resource,"target_id":"f"*32}}
        c={"classification":"LAB_POLICY_ADMISSION_CONSUMED","admission_id":A["admission_id"],
           "admission_sha256":A["admission_sha256"],"binding":b,
           "consumed_at":receipt()["consumed_at"],"execution_status":"NOT_EXECUTED",
           "production_authorized":False,"operational_decision":"DENY","executed_on_host":False}
        r={**receipt(),"binding":deepcopy(b),"classification":"SYNTHETIC_LAB_CAPACITY_ACTION_RECEIPT",
           "status":"FIXTURE_ACTION_COMPLETED",
           "policy_readback_sha256":hashlib.sha256(json.dumps(c,sort_keys=True,separators=(",",":")).encode()).hexdigest()}
        return r,c

    def test_three_distinct_scopes(self):
        for kind in CAPACITY_SCOPES:
            with self.subTest(kind=kind):
                r,c=self.pair(kind)
                validate_capacity_result(r,R,A,c)
                with self.assertRaises(ValueError):validate_result(r,R,A)

    def test_wrong_scope_and_authority(self):
        for kind in CAPACITY_SCOPES:
            for field,value in (("rule","E17_LAB_RESET_V1"),("profile","LIVE"),
                ("max_attempts",True),("run_id","RUN-"+"B"*16)):
                r,c=self.pair(kind)
                r["binding"][field]=value;c["binding"][field]=value
                with self.assertRaises(ValueError):validate_capacity_result(r,R,A,c)
            r,c=self.pair(kind)
            r["binding"]["lab_action"]["resource"]="NODE-CI-ROOT"
            with self.assertRaises(ValueError):validate_capacity_result(r,R,A,c)
            r,c=self.pair(kind)
            with self.assertRaises(ValueError):validate_capacity_result(r,dict(R,mode="LIVE"),A,c)

    def test_receipt_not_recovery_or_admission(self):
        for key,value in (("status","RECOVERED"),("production_authorized",True),
                          ("executed_on_host",True),("policy_readback_sha256","0"*64),
                          ("completed_at","2026-01-01T10:01:01+00:00")):
            r,c=self.pair("DISK_CAPACITY")
            r[key]=value
            with self.assertRaises(ValueError):validate_capacity_result(r,R,A,c)
        r,c=self.pair("DISK_CAPACITY")
        c["execution_status"]="EXECUTED"
        with self.assertRaises(ValueError):validate_capacity_result(r,R,A,c)
        r,c=self.pair("DISK_CAPACITY")
        with self.assertRaises(ValueError):validate_capacity_result(r,R,A,None)

if __name__=="__main__":unittest.main()
