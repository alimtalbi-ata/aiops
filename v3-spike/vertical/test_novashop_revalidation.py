"""Isolated test doubles: delayed renewal without a grant or simulated IA proof."""
import copy
import unittest
from unittest.mock import patch
from enterprise_context import digest
from novashop_lab import collect, topology_impact
from novashop_admission_contract import prepare_candidate
from novashop_revalidation import revalidate_after_delay

def obs(scenario,value,stamp,sample):
    return collect(scenario,reader=lambda p,q,t:sample if q.startswith("min(timestamp(") else value,clock=lambda:stamp)

class Renewal(unittest.TestCase):
    def test_expired_initial_receipt_and_fresh_independent_checks(self):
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
        candidate=prepare_candidate(p,target,clock=lambda:1007)
        for mutation in ("none","changed_version","changed_during","recovered","db_down","old_sample","foreign_evidence","expired_continuity","foreign_candidate","stale_after_read"):
            with self.subTest(mutation=mutation):
                c=copy.deepcopy(candidate); t=copy.deepcopy(target); second=copy.deepcopy(t)
                ctx=copy.deepcopy(context); now=1047; final=1048
                r=obs(redis,0,1047,1045); d=obs(pg,1,1047,1044)
                if mutation=="changed_version": t["service_version"]=18
                if mutation=="changed_during": second["service_version"]=18
                if mutation=="recovered": r=obs(redis,1,1047,1045)
                if mutation=="db_down": d=obs(pg,0,1047,1044)
                if mutation=="old_sample": r=p["fresh_redis"]
                if mutation=="foreign_evidence": ctx["evidence"][0]["payload_hash"]="c"*64
                if mutation=="expired_continuity": now=1128
                if mutation=="foreign_candidate": c["candidate_sha256"]="0"*64
                if mutation=="stale_after_read": final=1070
                from unittest.mock import Mock
                owner=Mock(side_effect=[t,second])
                clock=Mock(side_effect=[now,final])
                mono=Mock(side_effect=[0,1])
                with patch("novashop_revalidation.read_context",side_effect=[ctx,ctx]),patch("novashop_revalidation.collect",side_effect=[d,r]):
                    if mutation=="none":
                        out=revalidate_after_delay(p,c,owner,18110,"lab",18111,18112,clock=clock,monotonic_ns=mono)
                        self.assertEqual(out["initial_expires_at_unix"],1015)
                        self.assertEqual(out["observations_expire_at_unix"],1064)
                        self.assertEqual(out["operational_decision"],"DENY")
                        self.assertFalse(out["live_model_review_attested"])
                        self.assertFalse(out["action_authorized"])
                        self.assertEqual(c,candidate)
                    else:
                        with self.assertRaises(ValueError):
                            revalidate_after_delay(p,c,owner,18110,"lab",18111,18112,clock=clock,monotonic_ns=mono)

if __name__=="__main__": unittest.main()
