"""Contract only: existing single-use admission and effect fixtures."""
import copy
import time
import unittest
from unittest.mock import patch
from test_novashop_s3_admission import AdmissionTests
from novashop_s3_effect import execute_once
from novashop_s3_verify import VerifyJournal
from policy.lab_autonomy import digest
from datetime import datetime

class VerifyTests(unittest.TestCase):
    def setUp(self):
        self.f=AdmissionTests();self.f.setUp();self.addCleanup(self.f.doCleanups)
        self.j=self.f.journal;self.v=VerifyJournal(self.f.connect)
        # Reuse the live owner's actual original observation, plus fixture baseline.
        self.original={"run":self.f.snapshot["run"],"evidence":self.f.snapshot["evidence"],
            "observations":{"BASELINE":{"target":self.f.args[0]},"FAULT":self.f.owner.original()}}
        self.baseline={"target":self.f.args[0],"observed_at_ns":time.time_ns(),
            "media":[{"key":"products/1/"+k,"status":200,"bytes":10,"sha256":str(i)*64} for i,k in enumerate(("image.png","description.txt","demo.mp4"),1)],
            "persistent_witness":{"key":"products/1/e34-"+"a"*32+".txt","status":200,"bytes":9,"sha256":"d"*64},
            "order":{"id":"fixture-order","total_cents":100,"replayed":False}}
        self.sha=self.v.capture_baseline(lambda:copy.deepcopy(self.baseline))
        a=self.f.issue();self.aid=a["admission_id"];b=self.j.read(self.aid)["record"]["binding"]
        args={**a,"review_id":b["review_id"],"plan_sha256":b["plan_sha256"]}
        self.after=dict(b["target"],replicas=1,service_version=b["target"]["service_version"]+1,spec_sha256="f"*64)
        with patch("novashop_s3_effect.update_once",return_value=self.after):
            self.receipt=execute_once(self.j,args,execution_enabled=lambda:True)
        self.h={"classification":"NOVASHOP_TEMPORAL_SERVER_HISTORY","workflow_id":self.original["run"]["run_id"],
                "activity_attempt":1,"maximum_attempts":1,"history_event_count":10,"history_sha256":"a"*64,
                "event_ids":{"workflow_execution_started":1,"activity_task_scheduled":3,"activity_task_started":4,"activity_task_completed":5,"workflow_execution_completed":8},
                "result":self.receipt,"production_authorized":False}
        self.bad_media=False
    def measure(self):
        now=time.time_ns()
        s=dict(self.f.owner.original()["s3"],value=1,triggered=False,observed_at=int(now/1e9),
               oldest_sample_at=datetime.fromisoformat(self.receipt["completed_at"]).timestamp())
        # The sample timestamp must follow completion, and observed_at is integer.
        # Move the synthetic clock past the next whole second without sleeping.
        actual=int(now/1e9)
        s["oldest_sample_at"]=actual
        media=copy.deepcopy(self.baseline["media"])
        if self.bad_media:media[0]["sha256"]="e"*64
        return {"target":self.after,"s3":s,"media":media,"persistent_witness":self.baseline["persistent_witness"],
                "order_replay":{"status":200,"body":dict(self.baseline["order"],replayed=True)},
                "catalog":{"status":200,"body":[{"id":1}]},"observed_at_ns":now}
    def verify(self,cleanup=False):
        # Advance only the Verify wall clock by two seconds, not the live owner deadline.
        start=time.time_ns()
        with patch("novashop_s3_verify.time.time_ns",return_value=start+2_000_000_000):
            return self.v.verify(self.j,self.aid,self.sha,read_original=lambda:copy.deepcopy(self.original),
                read_history=lambda:copy.deepcopy(self.h),measure=self.measure,operator_cleanup=cleanup)
    def test_recovered(self):
        out=self.verify();self.assertEqual(out["status"],"RECOVERED")
        self.assertEqual(self.v.read(self.aid,self.j),out)
        self.assertFalse(out["learn_eligible"])
    def test_not_recovered(self):
        self.bad_media=True
        self.assertEqual(self.verify()["status"],"NOT_RECOVERED")
    def test_cleanup_refused(self):
        with self.assertRaises(ValueError):self.verify(True)
    def test_foreign_history_refused(self):
        self.h["activity_attempt"]=2
        with self.assertRaises(ValueError):self.verify()
if __name__=="__main__":unittest.main()
