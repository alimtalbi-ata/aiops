"""Focused pure-contract tests; no actual Core write or replay."""
import copy
import unittest
from core.v3_e32_reconcile import plan,digest

def fixture(verdict="RECOVERED"):
    run={"run_id":"RUN-"+"A"*16,"incident_id":"INC-CI-INGEST-"+"a"*32,
         "mode":"DEMO","scenario_id":"CI-INGEST","status":"CREATED","version":1}
    scope={"production_authorized":False,"learn_eligible":False,"signed_installation_qualified":False}
    identity={"run_id":run["run_id"],"incident_id":run["incident_id"],"source_sha":"a"*40,
              "review_id":"PAI-"+"b"*32,"target_id":"c"*32,"action_sha256":"d"*64,
              "verify_record_sha256":"e"*64,"component_verdict":verdict}
    probes={"baseline":5,"incident":0,"after":5 if verdict=="RECOVERED" else 0}
    joined={**scope,**identity,"classification":"E32_CACHE_RECIPE_RECEIPTS_JOINED_ONLY",
            "canonical_evidence_qualified":False,"resource":"NODE-CI-ENT-CACHE-PAY",
            "admission_id":"LAB-"+"f"*32,"plan_sha256":"1"*64,
            "policy_readback_sha256":"2"*64,"temporal_history_sha256":"3"*64,
            "probe_successes":probes}
    canonical={**scope,**identity,"classification":"E32_CACHE_ORIGINAL_SIGNALS_READBACK_ONLY",
               "resource":joined["resource"],"incident_type":"CACHE_CONNECTION_FAILURE",
               "plan_sha256":joined["plan_sha256"],"joined_receipt_sha256":digest(joined),
               "operational_decision":"DENY","post_action_evidence_created":False,
               "original_signals":{"O00"+str(i):{"evidence_id":"EVD-"+str(i)*16,"payload_hash":str(i)*64} for i in range(1,4)}}
    owner={**scope,**identity,"classification":"E32_OWNER_SQLITE_REOPEN_READ_ONLY",
           "admission_id":joined["admission_id"],"joined_receipt_sha256":digest(joined),
           "probe_successes":copy.deepcopy(probes),"new_probes":0,"new_inferences":0,"new_actions":0,
           "policy_store_reopened":False,"service_restart_qualified":False}
    return run,joined,canonical,owner

class ReconciliationPlan(unittest.TestCase):
    def test_recovered(self):
        args=fixture(); before=copy.deepcopy(args)
        result=plan(*args)
        self.assertEqual(result["transitions"],["RUNNING","RESOLVED"])
        self.assertEqual(args,before)
        self.assertEqual(result,plan(*args))
        self.assertFalse(result["core_write_performed"])
        self.assertFalse(result["action_authorized"])
        self.assertFalse(result["learn_eligible"])

    def test_nonrecovered(self):
        self.assertEqual(plan(*fixture("NOT_RECOVERED"))["transitions"],["RUNNING","BLOCKED"])

    def test_no_durable_readback(self):
        r,j,c,_=fixture()
        with self.assertRaises(ValueError): plan(r,j,c,{})

    def test_foreign_identity(self):
        for index,key,value in [(0,"mode","LIVE"),(0,"status","RESOLVED"),(0,"version",True),
                                (1,"production_authorized",True),(2,"review_id","PAI-"+"f"*32),
                                (3,"run_id","RUN-"+"B"*16),(3,"verify_record_sha256","9"*64),
                                (3,"new_actions",1),(3,"joined_receipt_sha256","0"*64)]:
            with self.subTest(key=key,index=index):
                args=fixture(); args[index][key]=value
                with self.assertRaises(ValueError): plan(*args)

    def test_probe_verdict_mismatch_even_with_rebound_receipt(self):
        r,j,c,o=fixture()
        j["probe_successes"]["after"]=0; o["probe_successes"]["after"]=0
        c["joined_receipt_sha256"]=o["joined_receipt_sha256"]=digest(j)
        with self.assertRaises(ValueError): plan(r,j,c,o)

    def test_duplicate_evidence(self):
        r,j,c,o=fixture()
        c["original_signals"]["O002"]=c["original_signals"]["O001"]
        with self.assertRaises(ValueError): plan(r,j,c,o)

if __name__=="__main__":
    unittest.main()
