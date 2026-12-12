"""Rebuild the actual E32 ingestion contract without a socket or database."""
import unittest
from copy import deepcopy
from unittest.mock import patch

from core_ingest import create_run
from dependency_cache_canonical_readback import verify_ingestion_batch
from dependency_component_archive import digest
from dependency_preaction_review_binding import bind_readback, owner_review_rows
from lab_service_dependency_fixtures import DependencyFixture
import test_dependency_preaction_review_binding as binding_fixtures
from test_dependency_preaction_evidence import context

RID="RUN-ABCDE00000000001"


class NativeBatchRoundtrip(unittest.TestCase):
    def test_owner_rows_round_trip_through_ingestion_and_private_reconstruction(self):
        target=DependencyFixture("CACHE_CONNECTION_FAILURE")
        target.state="BASELINE"
        def sample():
            ok=target.state=="BASELINE"
            return dict(samples=[dict(status="SUCCESS" if ok else "UNAVAILABLE",elapsed_ns=100)]*5,
                        successes=5 if ok else 0,failures=0 if ok else 5)
        with patch.object(target,"probe",side_effect=sample):
            owner,observation,bundle=binding_fixtures.ReviewBindingTests().make(target)
            records=owner_review_rows(owner,observation,bundle,binding_fixtures.STAMP)
        self.assertEqual(len(records),3)
        seen={}
        posts=[]
        def post(_port,_token,path,body):
            posts.append(path)
            if path=="/api/incidents":
                seen["iid"]="INC-"+body["external_id"]
                seen["pin"]=body["payload"]["batch_sha256"]
                return {"incident_id":seen["iid"],"synthetic":True}
            if path=="/api/runs":
                self.assertEqual(body["incident_id"],seen["iid"])
                return {"run_id":RID}
            self.fail("unexpected Core request")
        def read(_port,_token,rid):
            self.assertEqual(rid,RID)
            return {"run":{"run_id":RID,"incident_id":seen["iid"],"mode":"DEMO"}}
        with patch("core_ingest.post_core_json",side_effect=post),patch("core_ingest.read_run",side_effect=read):
            result=create_run(records,18148,"a"*64)
        self.assertEqual(posts,["/api/incidents","/api/runs"])
        incident,=result["correlation"]["incidents"]
        core,ctx=context(records)
        core["run"]["run_id"]=ctx["run_id"]=RID
        core["run"]["incident_id"]=seen["iid"]
        binding=bind_readback(lambda rid:deepcopy((core,ctx)),RID,bundle)
        refs=binding["bindings"]
        items=[]
        for row in ctx["verified_signals"]:
            payload={"signal":row["signal"],"resource":incident["resource"],"correlation_id":incident["id"],
                     "run_id":RID,"incident_id":seen["iid"]}
            items.append({"evidence_id":row["evidence_id"],"payload":payload,"payload_hash":digest(payload)})
        self.assertEqual(verify_ingestion_batch(items[::-1],refs,seen["iid"],seen["pin"]),seen["pin"])
        altered=seen["pin"][:-1]+("0" if seen["pin"][-1]!="0" else "1")
        with self.assertRaisesRegex(ValueError,"ingestion batch mismatch"):
            verify_ingestion_batch(items,refs,seen["iid"],altered)
        self.assertEqual(target.attempts,0)


if __name__=="__main__":
    unittest.main()
