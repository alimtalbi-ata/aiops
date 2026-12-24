"""Real local probes and normalization; mocked model and product HTTP transport."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"vertical"))
from enterprise_proxy_preaction import EnterprisePreactionOwner
from enterprise_proxy_preaction_review import review
from enterprise_proxy_preaction_binding import rows_for,bind_readback,publish
from lab_enterprise_component_proxies import EnterpriseProxy,KINDS,digest
from ingestion_demo import ingest
from test_enterprise_proxy_ai_review import A,C,RID
from test_enterprise_proxy_preaction_review import answer


def context(rows):
    inc=ingest(rows)["incidents"][0]
    signals=[{"evidence_id":"EVD-"+format(i+1,"016X"),"payload_hash":digest(s),"signal":s}
             for i,s in enumerate(inc["evidence"])]
    refs=[{k:x[k] for k in ("evidence_id","payload_hash")} for x in signals]
    return ({"run":{"run_id":RID,"incident_id":"INC-CI-INGEST-"+"a"*32,"mode":"DEMO"},
             "production_authorized":False},
            {"classification":"SYNTHETIC_LAB_CONTEXT","run_id":RID,"root":inc["resource"],
             "policy":"DENY","production_authorized":False,"evidence":refs,"verified_signals":signals})


class BindingTests(unittest.TestCase):
    def make_review(self,target):
        owner=EnterprisePreactionOwner(target)
        target.inject();receipt=owner.observe()
        with patch("enterprise_proxy_preaction_review.call",side_effect=answer):
            bundle=review(owner,receipt,A,C)
        return owner,receipt,bundle

    def test_three_family_publication_and_replay(self):
        for kind in KINDS:
            with EnterpriseProxy(kind) as target:
                owner,receipt,bundle=self.make_review(target)
                rows=rows_for(receipt,bundle)
                self.assertEqual(len(rows),4)
                self.assertTrue(all(len(r["enterprise"]["message"])<=256 for r in rows))
                ctx=context(rows)
                reader=lambda _:deepcopy(ctx)
                expected=bind_readback(reader,RID,receipt,bundle)
                with patch("core_ingest.create_and_persist",return_value={
                    "core":ctx[0],"production_authorized":False,"stored_evidence":ctx[1]["evidence"]}) as create:
                    self.assertEqual(publish(owner,receipt,bundle,18110,"fixture",18112,reader),expected)
                    create.assert_called_once_with(rows,18110,"fixture",18112)
                    with self.assertRaises(ValueError):publish(owner,receipt,bundle,18110,"fixture",18112,reader)
                    self.assertEqual(create.call_count,1)
                self.assertEqual(set(expected["bindings"]),{"O001","O002","O003"})
                self.assertFalse(expected["live_freshness_attested"])
                self.assertFalse(expected["action_authorized"])
                target.restore(target_id=target.target_id)
                self.assertEqual(bind_readback(reader,RID,receipt,bundle),expected)

    def test_prompt_version_compatibility(self):
        with EnterpriseProxy("NAS_PROTOCOL_UNAVAILABLE") as target:
            owner,receipt,bundle=self.make_review(target)
            for versions in (("E33_V2","E33_V2"),("E33_V4","E33_V4"),
                             ("E33_V2","E33_V4"),("E33_V4","E33_V2")):
                with self.subTest(versions=versions):
                    candidate=deepcopy(bundle)
                    v=candidate["review"]
                    for call,version in zip(v["invocations"],versions):
                        call["prompt_version"]=version
                    v["review_sha256"]=digest({k:x for k,x in v.items() if k!="review_sha256"})
                    if versions[0]==versions[1]:
                        self.assertEqual(len(rows_for(receipt,candidate)),4)
                    else:
                        with self.assertRaisesRegex(ValueError,"mixed prompt versions"):
                            rows_for(receipt,candidate)

    def test_rehashed_review_refused_by_owner(self):
        with EnterpriseProxy("NAS_PROTOCOL_UNAVAILABLE") as target:
            owner,receipt,bundle=self.make_review(target)
            bad=deepcopy(bundle)
            bad["review"]["critic"]["verdict"]="CHALLENGE_CANDIDATE"
            bad["review"]["state"]="DISPUTED"
            bad["review"]["review_sha256"]=digest({k:v for k,v in bad["review"].items() if k!="review_sha256"})
            rows_for(receipt,bad)
            with patch("core_ingest.create_and_persist") as create,self.assertRaises(ValueError):
                publish(owner,receipt,bad,18110,"fixture",18112,lambda _:None)
            create.assert_not_called()

    def test_wrong_signal_and_context(self):
        with EnterpriseProxy("VCENTER_API_DOWN") as target:
            owner,receipt,bundle=self.make_review(target)
            ctx=context(rows_for(receipt,bundle))
            for mutation in ("missing","foreign","authority"):
                bad=deepcopy(ctx)
                if mutation=="missing":bad[1]["verified_signals"].pop()
                elif mutation=="foreign":bad[1]["verified_signals"][0]["signal"]["enterprise"]["message"]="{}"
                else:bad[1]["production_authorized"]=True
                with self.assertRaises(ValueError):bind_readback(lambda _:bad,RID,receipt,bundle)

    def test_expired_or_restored_owner_no_publication(self):
        for mode in ("expired","restored"):
            with EnterpriseProxy("NAS_PROTOCOL_UNAVAILABLE") as target:
                owner,receipt,bundle=self.make_review(target)
                if mode=="restored":
                    target.restore(target_id=target.target_id)
                    with patch("core_ingest.create_and_persist") as create,self.assertRaises(ValueError):
                        publish(owner,receipt,bundle,18110,"fixture",18112,lambda _:None)
                else:
                    deadline=owner.admission_deadline(receipt)
                    with patch("enterprise_proxy_preaction.time.monotonic_ns",return_value=deadline),patch("core_ingest.create_and_persist") as create,self.assertRaises(ValueError):
                        publish(owner,receipt,bundle,18110,"fixture",18112,lambda _:None)
                create.assert_not_called()


if __name__=="__main__":
    unittest.main()
