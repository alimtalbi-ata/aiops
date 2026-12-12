"""Isolated test doubles for read-only preflight, not physical qualification."""
import copy
import unittest
from unittest.mock import patch
from novashop_lab import collect, topology_impact, fresh_records
from novashop_preaction import read_redis_preflight, REDIS, POSTGRES

class NovaShopPreflightTest(unittest.TestCase):
    def observation(self,scenario,value,stamp,sample):
        return collect(scenario,reader=lambda p,q,t:sample if q.startswith("min(timestamp(") else value,clock=lambda:stamp)

    def test_preflight_guards(self):
        rid="RUN-1234567890ABCDEF"
        original=self.observation(REDIS,0,1000,995)
        current=self.observation(REDIS,0,1006,1005)
        db=self.observation(POSTGRES,1,1006,1004)
        context={"classification":"NOVASHOP_READONLY_RUN_CONTEXT","operational_decision":"DENY",
                 "production_authorized":False,"action_authorized":False,"rca":"UNKNOWN",
                 "core":{"run":{"run_id":rid,"incident_id":"INC-CI-INGEST-"+"a"*32,"mode":"DEMO","status":"CREATED"}},
                 "historical_observation":original,"evidence":[{"evidence_id":"EVD-1234567890ABCDEF","payload_hash":"a"*64}],
                 "potential_impact":topology_impact(REDIS)}
        for mutation in ("none","stale","same_sample","recovered","db_down","changed_context","foreign_run"):
            with self.subTest(mutation=mutation):
                c=copy.deepcopy(context); r=copy.deepcopy(current); d=copy.deepcopy(db); now=1007
                if mutation=="stale": now=1016
                if mutation=="same_sample": r["oldest_sample_at"]=995
                if mutation=="recovered": r=self.observation(REDIS,1,1006,1005)
                if mutation=="db_down": d=self.observation(POSTGRES,0,1006,1004)
                if mutation=="foreign_run": c["core"]["run"]["run_id"]="RUN-0000000000000000"
                second=copy.deepcopy(c)
                if mutation=="changed_context": second["evidence"][0]["payload_hash"]="b"*64
                def fresh(snapshot,*,clock=lambda:now):
                    return fresh_records(snapshot,clock=clock)
                with patch("novashop_preaction.read_context",side_effect=[c,second]),patch("novashop_preaction.collect",side_effect=[d,r]),patch("novashop_preaction.fresh_records",side_effect=fresh),patch("novashop_preaction.time.time",return_value=now),patch("novashop_preaction.time.monotonic_ns",side_effect=[0,1]):
                    if mutation=="none":
                        out=read_redis_preflight(18110,"lab",rid,18111,18112)
                        self.assertEqual(out["operational_decision"],"DENY")
                        self.assertFalse(out["policy_admission_issued"])
                        self.assertFalse(out["worker_executed"])
                        from novashop_admission_contract import prepare_candidate
                        target={"classification":"NOVASHOP_REDIS_SWARM_TARGET_READONLY","service_id":"a"*25,
                                "service_name":"novashop_redis","stack":"novashop","image":"redis:7.4-alpine",
                                "desired_replicas":0,"spec_sha256":"b"*64,"service_version":17,"resource":"novashop-redis",
                                "twin_root":"NODE-CI-NOVASHOP-REDIS","action_authorized":False,"production_authorized":False}
                        plan=prepare_candidate(out,target,clock=lambda:now)
                        self.assertEqual(plan["operational_decision"],"DENY")
                        self.assertEqual(plan["candidate_replica_target"],1)
                        self.assertEqual(plan["expires_at_unix"],1015)
                        self.assertFalse(plan["policy_admission_issued"])
                        for key,value in (("resource","NODE-CI-ENT-CACHE-PAY"),("desired_replicas",1),
                                          ("stack","foreign"),("image","redis:latest"),("service_version",0),("service_version",True),("action_authorized",True)):
                            wrong={**target,key:value}
                            with self.assertRaises(ValueError): prepare_candidate(out,wrong,clock=lambda:now)
                        with self.assertRaises(ValueError): prepare_candidate(out,target,clock=lambda:1016)

                    else:
                        with self.assertRaises(ValueError): read_redis_preflight(18110,"lab",rid,18111,18112)

if __name__=="__main__": unittest.main()
