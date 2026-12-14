"""Fixture-only E34 producer tests; no model or Docker execution."""
import copy
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from test_novashop_s3_preaction import PreactionTests
from novashop_s3_preaction import prepare
from novashop_s3_admission import LiveS3Owner
from novashop_s3_review import ReviewJournal
from policy.lab_autonomy import digest
class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.args=PreactionTests().fixture()
        first=True
        def probe():
            nonlocal first
            a=copy.deepcopy(self.args);now=int(time.time())-(3 if first else 0)
            first=False
            for row in a[2:4]:row.update(observed_at=now,oldest_sample_at=now-1)
            return prepare(*a,now=now)
        self.owner=LiveS3Owner(probe)
        self.journal=ReviewJournal(lambda:sqlite3.connect(Path(self.temp.name)/"review.db"))
        self.providers=({"model":"fixture-a","endpoint":"http://127.0.0.1:18001/v1/chat/completions"},{"model":"fixture-c","endpoint":"http://127.0.0.1:18002/v1/chat/completions"})
    def loader(self,original,fresh):
        run={"run_id":"RUN-1234567890ABCDEF","incident_id":"INC-CI-INGEST-"+"b"*32,"mode":"DEMO","status":"CREATED","scenario_id":"CI-INGEST"}
        baseline={"target":self.args[0],"s3":dict(original["s3"],value=1,triggered=False)}
        obs={"BASELINE":baseline,"FAULT":original,"REFRESH":fresh}
        refs=[{"evidence_id":f"EVD-{i:016X}","run_id":run["run_id"],"incident_id":run["incident_id"],"observation_role":role,
               "payload_hash":digest({"run_id":run["run_id"],"incident_id":run["incident_id"],"observation_role":role,"observation":obs[role]})}
              for i,role in enumerate(obs,1)]
        return {"run":run,"evidence":refs,"observations":obs}
    def test_persist_and_no_replay(self):
        def fake(role,provider,payload,timeout,domain):
            self.assertEqual(domain,"NOVASHOP_PREACTION_V2")
            return {"candidate_id":"C001","evidence_ids":["O001","O002","O003"],"verdict":"SELECT_CANDIDATE" if role=="ANALYST" else "AGREE_CANDIDATE"},{
                "role":role,"model":provider["model"],"prompt_version":"E34_V2","status":"RECEIVED"}
        with patch("novashop_s3_review.call",side_effect=fake) as calls,patch("novashop_s3_review.validate_receipt",side_effect=lambda x:x):
            result=self.journal.execute(self.owner,self.loader,*self.providers)
            self.assertEqual(result["review"]["state"],"OBSERVATION_SUPPORTED")
            self.assertTrue(result["review"]["receipt_persisted"])
            self.assertFalse(result["review"]["action_authorized"])
            with self.assertRaises(ValueError):self.journal.execute(self.owner,self.loader,*self.providers)
            self.assertEqual(calls.call_count,2)
    def test_reserve_prevents_second_call(self):
        def fake(role,provider,payload,timeout,domain):
            return {"candidate_id":"C001","evidence_ids":["O001","O002","O003"],"verdict":"SELECT_CANDIDATE"},{
                "role":role,"model":provider["model"],"prompt_version":"E34_V2","status":"RECEIVED"}
        with patch("novashop_s3_review.model_budget",side_effect=[10,0]),patch("novashop_s3_review.call",side_effect=fake) as calls,patch("novashop_s3_review.validate_receipt",side_effect=lambda x:x):
            result=self.journal.execute(self.owner,self.loader,*self.providers)
            self.assertEqual(result["review"]["state"],"UNKNOWN")
            self.assertIsNone(result["review"]["critic"])
            self.assertTrue(result["review"]["receipt_persisted"])
            calls.assert_called_once()
    def test_measured_e34_timing(self):
        # UTC query and minimum sample timestamps from LAB archive 16688213181.
        # This checks chronology alone; the late sample cannot revive an expired review.
        from novashop_s3_admission import independent_pair
        def pair(at,oldest):
            return {k:dict(observed_at=at,oldest_sample_at=oldest) for k in ("s3","postgres")}
        old=pair(1797184163,1797184160.745)
        self.assertFalse(independent_pair(old,pair(1797184164,1797184160.745)))
        self.assertFalse(independent_pair(old,pair(1797184164,1797184163)))
        with self.assertRaises(ValueError):independent_pair(old,pair(1797184164,1797184165))
        with self.assertRaises(ValueError):independent_pair(old,pair(1797184164,1797184159))
        self.assertTrue(independent_pair(old,pair(1797184295,1797184290.745)))

    def test_waits_until_both_dependencies_advance(self):
        from novashop_s3_review import confirm
        start=self.owner.deadline()
        old=self.owner.original()
        valid=self.owner.refresh()
        partial=copy.deepcopy(valid)
        partial["postgres"]=copy.deepcopy(old["postgres"])
        partial["observation_sha256"]=digest({k:v for k,v in partial.items() if k!="observation_sha256"})
        with patch.object(self.owner,"_probe",side_effect=[old,partial,valid]),patch("novashop_s3_review.time.sleep") as pause:
            self.assertEqual(confirm(self.owner),valid)
            self.assertEqual(pause.call_count,2)
            self.assertEqual(self.owner.deadline(),start)

    def test_frozen_scrape_exits_before_publication(self):
        from unittest.mock import Mock
        publish=Mock()
        start=self.owner.deadline()-60_000_000_000
        with patch.object(self.owner,"refresh",return_value=self.owner.original()), \
             patch("novashop_s3_review.time.monotonic_ns",side_effect=[start,start,start,start,start+10_000_000_000]), \
             patch("novashop_s3_review.time.sleep"),patch("novashop_s3_review.call") as calls:
            with self.assertRaisesRegex(ValueError,"No independent"):
                self.journal.execute(self.owner,publish,*self.providers)
            publish.assert_not_called()
            calls.assert_not_called()

    def test_foreign_payload_rejected(self):
        def altered(o,f):
            x=self.loader(o,f);x["evidence"][0]["payload_hash"]="a"*64;return x
        with patch("novashop_s3_review.call") as calls:
            with self.assertRaises(ValueError):self.journal.execute(self.owner,altered,*self.providers)
            calls.assert_not_called()
    def _provider(self,request,timeout):
        # Exercise real serialization, schema validation and receipt checks, no socket.
        import io,json
        body=json.loads(request.data)
        who=body["model"]
        verdict="SELECT_CANDIDATE" if who=="fixture-a" else self.critic_vote
        vote={"verdict":verdict,"candidate_id":"C001","evidence_ids":["O001","O002","O003"]}
        if verdict=="ABSTAIN":
            vote.update(candidate_id=None,evidence_ids=[])
        message={"content":json.dumps(vote)}
        return io.BytesIO(json.dumps({"model":who,"choices":[{"finish_reason":"stop","message":message}]}).encode())

    def test_explicit_critic_wire(self):
        # Frozen native request digests from the seven-call private LAB matrix.
        import hashlib,json
        from dual_model_advisory import call
        controls=[
            ({}, "2f5dc211d6a7067610375f8a6ea8bf5d60da71bf0d5e42861f850c5cf85afa6c"),
            ({"pg_up":[1.0,0.0]}, "c16809304c44a2acf6f1b1fdef2d034eb532dc1807fdbe9735337b93f6ea685a"),
            ({"media_503":[3,2]}, "24e16a9c1d80403aaf62b169290f01344b9e33c090bfff6fbbaf5e2bfef19dd7"),
            ({"s3_up":[1.0,0.0,1.0]}, "4d0bea073ae18200e760a11476737e4cc268777c43483c7615eda88e24b0b882"),
        ]
        fixed={"candidate_id":"C001","evidence_ids":["O001","O002","O003"]}
        self.critic_vote="ABSTAIN"
        provider=dict(self.providers[1],model="qwen2.5:7b-instruct")
        for change,expected in controls:
            item=dict(fixed,pg_up=[1.0,1.0],media_503=[3,3],s3_up=[1.0,0.0,0.0])
            item.update(change)
            data={"classification":"NOVASHOP_S3_LIVE_PREACTION_ONLY","candidates":[item],
                  "analyst_selection":dict(fixed,verdict="SELECT_CANDIDATE")}
            with self.subTest(change=change),patch("dual_model_advisory.build_opener") as client:
                client.return_value.open.side_effect=self._provider
                _,inv=call("CRITIC",provider,data,10,domain="NOVASHOP_CRITIC_V3")
                self.assertEqual(inv["prompt_version"],"E34_V3")
                self.assertEqual(inv["status"],"RECEIVED")
                body=json.loads(client.return_value.open.call_args.args[0].data)
                native={"model":body["model"],"messages":body["messages"],"stream":True,
                        "keep_alive":"10m","format":body["response_format"]["json_schema"]["schema"],
                        "options":{"num_predict":body["max_tokens"],"temperature":0,"num_ctx":2048,"num_thread":2}}
                raw=json.dumps(native,separators=(",",":"),allow_nan=False).encode()
                self.assertEqual(hashlib.sha256(raw).hexdigest(),expected)
        with patch("dual_model_advisory.build_opener") as client:
            for role,bad in (("ANALYST",data),("CRITIC",dict(data,extra=True)),
                             ("CRITIC",dict(data,candidates=[dict(item,pg_up=[True,1])])),
                             ("CRITIC",dict(data,candidates=[dict(item,s3_up=[1,0])])),
                             ("CRITIC",dict(data,analyst_selection=dict(fixed,verdict="ABSTAIN")))):
                with self.assertRaises(ValueError):call(role,provider,bad,domain="NOVASHOP_CRITIC_V3")
            client.assert_not_called()

    def test_opt_in_not_admissible_even_on_agreement(self):
        from novashop_s3_admission import evaluate
        def db():return sqlite3.connect(Path(self.temp.name)/"review.db")
        with self.assertRaises(ValueError):ReviewJournal(db,critic_prompt="unknown")
        opt=ReviewJournal(db,critic_prompt="E34_V3")
        frozen={}
        def loader(*args):
            frozen.update(self.loader(*args))
            return frozen
        self.critic_vote="AGREE_CANDIDATE"
        with patch("dual_model_advisory.build_opener") as client:
            client.return_value.open.side_effect=self._provider
            result=opt.execute(self.owner,loader,*self.providers)
            r=result["review"]
            self.assertEqual(r["classification"],"NOVASHOP_S3_EXPERIMENTAL_REVIEW_ONLY")
            self.assertEqual([x["prompt_version"] for x in r["invocations"]],["E34_V2","E34_V3"])
            self.assertEqual(r["state"],"OBSERVATION_SUPPORTED")
            self.assertEqual(r["operational_decision"],"DENY")
            self.assertFalse(r["action_authorized"] or r["production_authorized"])
            key=r["review_id"]
            self.assertEqual(ReviewJournal(db,critic_prompt="E34_V3").read(key,self.owner,lambda:frozen),result)
            with self.assertRaises(ValueError):self.journal.read(key,self.owner,lambda:frozen)
            with self.assertRaises(ValueError):evaluate(key,result,self.owner,enabled=True)
            with self.assertRaises(ValueError):self.journal.execute(self.owner,self.loader,*self.providers)
            self.assertEqual(client.return_value.open.call_count,2)

    def test_comparison_default_keeps_v2(self):
        from novashop_s3_admission import evaluate
        self.critic_vote="AGREE_CANDIDATE"
        with patch("dual_model_advisory.build_opener") as client:
            client.return_value.open.side_effect=self._provider
            result=self.journal.execute(self.owner,self.loader,*self.providers)
        r=result["review"]
        self.assertEqual([x["prompt_version"] for x in r["invocations"]],["E34_V2","E34_V2"])
        self.assertEqual(evaluate(r["review_id"],result,self.owner,enabled=True)["run_id"],r["run_id"])

    def test_experimental_dissent_and_abstention(self):
        for verdict,state in (("ABSTAIN","UNKNOWN"),("CHALLENGE_CANDIDATE","DISPUTED")):
            with self.subTest(verdict=verdict),patch("dual_model_advisory.build_opener") as client:
                self.critic_vote=verdict
                client.return_value.open.side_effect=self._provider
                journal=ReviewJournal(lambda:sqlite3.connect(Path(self.temp.name)/(verdict+".db")),critic_prompt="E34_V3")
                result=journal.execute(self.owner,self.loader,*self.providers)["review"]
                self.assertEqual(result["state"],state)
                self.assertEqual(result["operational_decision"],"DENY")
                self.assertTrue(result["receipt_persisted"])
                self.assertEqual(client.return_value.open.call_count,2)

if __name__=="__main__":unittest.main()
