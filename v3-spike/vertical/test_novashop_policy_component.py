"""Isolated test double for existing Policy journal reuse, no service or Worker."""
import copy
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from enterprise_context import digest
from novashop_lab import collect, topology_impact
from novashop_admission_contract import prepare_candidate
from novashop_policy_component import NovaShopAdmissionJournal

def obs(scenario,value,stamp,sample):
    return collect(scenario,reader=lambda p,q,t:sample if q.startswith("min(timestamp(") else value,clock=lambda:stamp)

class PolicyComponent(unittest.TestCase):
    def test_single_use_and_strict_boundary(self):
        redis="NOVASHOP_REDIS_DOWN"; pg="NOVASHOP_POSTGRES_DOWN"
        original=obs(redis,0,1000,995)
        context={"historical_observation":original,"evidence":[{"evidence_id":"EVD-1234567890ABCDEF","payload_hash":"a"*64}]}
        p={"classification":"NOVASHOP_LIVE_REDIS_PREFLIGHT_READONLY","operational_decision":"DENY",
           "rca":"UNKNOWN","run_id":"RUN-1234567890ABCDEF","incident_id":"INC-CI-INGEST-"+"a"*32,
           "evidence":context["evidence"],"context_sha256":digest(context),"resource":"novashop-redis",
           "twin_root":topology_impact(redis)["twin_root"],"original":original,
           "fresh_redis":obs(redis,0,1006,1005),"postgres":obs(pg,1,1006,1004),
           "freshness_checked_at":1007,"elapsed_ns":1,
           **{k:False for k in ("action_authorized","production_authorized","policy_admission_issued","worker_executed","verify_attested","learn_eligible")}}
        target={"classification":"NOVASHOP_REDIS_SWARM_TARGET_READONLY","service_id":"a"*25,
                "service_name":"novashop_redis","stack":"novashop","image":"redis:7.4-alpine",
                "desired_replicas":0,"spec_sha256":"b"*64,"service_version":17,"resource":"novashop-redis",
                "twin_root":p["twin_root"],"action_authorized":False,"production_authorized":False}
        c=prepare_candidate(p,target,clock=lambda:1007)
        rid=c["run_id"]; review_id="NRI-"+digest([rid,c["candidate_sha256"]])[:32]
        review={"state":"OBSERVATION_SUPPORTED"}  # actual model validator independently tested; deliberately mocked here.
        record={"classification":"NOVASHOP_E34_RETAINED_ADVISORY_LEDGER","review_id":review_id,
                "run_id":rid,"preflight":p,"candidate":c,"assessment":review,"review_completed_at":1043}
        r={"review_id":review_id,"receipt_sha256":digest(record),"assessment":review,
           "review_completed_at":1043,"receipt_persisted":True,"live_freshness_attested":False,"action_authorized":False,
           "production_authorized":False,"operational_decision":"DENY"}
        n={"classification":"NOVASHOP_REVALIDATED_OBSERVATIONS_READONLY","run_id":rid,
           "incident_id":c["incident_id"],"initial_candidate_sha256":c["candidate_sha256"],
           "initial_expires_at_unix":c["expires_at_unix"],"context_sha256":c["context_sha256"],
           "evidence":c["evidence"],"target":target,"fresh_redis":obs(redis,0,1047,1045),
           "postgres":obs(pg,1,1047,1044),"checked_at":1048,"elapsed_ns":1,"observations_expire_at_unix":1064,
           "operational_decision":"DENY",**{k:False for k in ("live_model_review_attested","policy_admission_issued",
           "action_authorized","production_authorized","worker_executed","verify_attested","learn_eligible")}}
        n["revalidation_sha256"]=digest(n)
        bundle={"preflight":p,"candidate":c,"ledger":r,"renewal":n,"review_completed_at":1043}
        with tempfile.TemporaryDirectory() as root, patch("novashop_policy_component.validate_redis_review",return_value=review):
            connect=lambda:sqlite3.connect(Path(root)/"policy.db")
            now=[1049]; live=[target]; enabled=[True]
            j=NovaShopAdmissionJournal(connect,lambda _:bundle,lambda _:context,lambda:live[0],
                                        enabled=lambda:enabled[0],clock=lambda:now[0])
            bundle["review_completed_at"]=1042
            with self.assertRaises(ValueError):j.issue(review_id)
            bundle["review_completed_at"]=1043
            first=j.issue(review_id)
            with self.assertRaises(ValueError):j.issue(review_id)
            live[0]={**target,"service_version":18}
            with self.assertRaises(ValueError):j.consume(first["admission_id"],first["admission_sha256"],rid)
            live[0]=target
            now[0]=1064
            with self.assertRaises(ValueError):j.consume(first["admission_id"],first["admission_sha256"],rid)
            now[0]=1049
            enabled[0]=False
            with self.assertRaises(ValueError):j.consume(first["admission_id"],first["admission_sha256"],rid)
            enabled[0]=True
            # This clock is an isolated double; actual owner uses wall time and never resets an expired admission.
            receipt=j.consume(first["admission_id"],first["admission_sha256"],rid)
            self.assertEqual(receipt["execution_status"],"NOT_EXECUTED")
            self.assertFalse(receipt["production_authorized"])
            with self.assertRaises(ValueError):j.consume(first["admission_id"],first["admission_sha256"],rid)

if __name__=="__main__":unittest.main()
