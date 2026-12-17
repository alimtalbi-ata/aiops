import sqlite3,tempfile,unittest,json
from pathlib import Path
from unittest.mock import patch
from autonomous_resolution_memory import _remember_reference
from enterprise_context import digest
from learned_rag_references import references,SCOPES,NOVASHOP,NOVASHOP_SCOPE
from model_attestation import SPECS
from rag_model_advisory import prepare,wire_projection
import test_rag_model_advisory as rag_tests

class LearnedRagTest(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory();self.addCleanup(d.cleanup)
        self.path=Path(d.name)/"memory.sqlite"
        self.current=["RUN-"+"D"*16,"RUN-"+"E"*16]
        self.evidence=[{"occurred_at":"2026-02-01T00:00:00Z","run_id":self.current[0],
                        "evidence_id":"EVD-9000000000000000","payload_hash":"a"*64}]
    def connect(self):return sqlite3.connect(self.path)
    def save(self,resource,**changes):
        kind,action,measurement,_=SCOPES[resource]
        content={"source_run_id":"RUN-"+"A"*16,"comparison_run_id":"RUN-"+"B"*16,"refresh_run_id":"RUN-"+"C"*16,
            "scope":resource,"incident_type":kind,"action":action,"measurement_classification":measurement,
            "classification":"SYNTHETIC_MEASURED_RESOLUTION_REFERENCE","outcome":"RECOVERED","root_cause":"UNKNOWN",
            "observed_evidence":False,"production_authorized":False,"action_authorized":False,
            "causality_established":False,"operational_decision":"DENY",**changes}
        row=_remember_reference(self,content)
        row["learned_at"]="2026-01-01T00:00:00+00:00"
        with self.connect() as db:db.execute("UPDATE measured_resolution_memory SET payload=?,payload_hash=? WHERE case_id=?",(json.dumps(row),digest(row),row["case_id"]))
        return row
    def test_empty_and_unknown(self):
        self.assertEqual(references(self,next(iter(SCOPES)),self.current,self.evidence),[])
        self.assertEqual(references(self,"foreign",self.current,self.evidence),[])
    def test_three_domains(self):
        for i,resource in enumerate(SCOPES):
            case=self.save(resource,source_run_id="RUN-"+str(i)*16)
            out=references(self,resource,self.current,self.evidence)
            self.assertEqual(len(out),1)
            self.assertEqual(out[0]["reference_id"],case["case_id"])
            self.assertFalse(out[0]["observed_evidence"])
            self.assertNotIn(case["action"],out[0]["excerpt"])
    def test_same_run_and_future_excluded(self):
        resource=next(iter(SCOPES));case=self.save(resource)
        for key in ("source_run_id","comparison_run_id","refresh_run_id"):
            self.assertEqual(references(self,resource,[case[key]],self.evidence),[])
        self.assertEqual(references(self,resource,self.current,[{"occurred_at":"2025-01-01T00:00:00Z"}]),[])
    def test_invalid_or_tampered(self):
        resource=next(iter(SCOPES));self.save(resource,action_authorized=True)
        with self.assertRaises(ValueError):references(self,resource,self.current,self.evidence)
        with self.connect() as db:db.execute("UPDATE measured_resolution_memory SET payload_hash=?",("0"*64,))
        with self.assertRaises(ValueError):references(self,resource,self.current,self.evidence)
    def save_novashop(self,**changes):
        kind,action,measurement,_=NOVASHOP_SCOPE
        content={"source_run_id":"RUN-"+"A"*16,"comparison_run_id":"RUN-"+"B"*16,
                 "scope":NOVASHOP,"incident_type":kind,"action":action,"measurement_classification":measurement,
                 "classification":"SYNTHETIC_MEASURED_RESOLUTION_REFERENCE","outcome":"RECOVERED","root_cause":"UNKNOWN",
                 "observed_evidence":False,"production_authorized":False,"action_authorized":False,
                 "causality_established":False,"operational_decision":"DENY",
                 "model_attestations":[{"model":name,"manifest_sha256":sha,"expected_digest":sha,
                     "full_digest_preconfigured":True,"engine_version":"0.11.4"} for name,sha in SPECS],
                 **{k:"a"*64 for k in ("plan_sha256","review_receipt_sha256","action_receipt_sha256",
                      "policy_readback_sha256","verification_sha256","temporal_history_sha256")},
                 "original_evidence":[{"evidence_id":f"EVD-{i:016X}","payload_hash":"b"*64} for i in (1,2,3)],
                 "comparison_evidence":[{"evidence_id":"EVD-0000000000000004","payload_hash":"c"*64}],
                 **changes}
        row=_remember_reference(self,content)
        row["learned_at"]="2026-01-01T00:00:00+00:00"
        with self.connect() as db:
            db.execute("UPDATE measured_resolution_memory SET payload=?,payload_hash=? WHERE case_id=?",(json.dumps(row),digest(row),row["case_id"]))
        return row
    def test_novashop_historical_scope(self):
        row=self.save_novashop()
        out=references(self,NOVASHOP,self.current,self.evidence)
        self.assertEqual(len(out),1)
        self.assertEqual(out[0]["reference_id"],row["case_id"])
        self.assertFalse(out[0]["observed_evidence"])
        self.assertNotIn(row["action"],out[0]["excerpt"])
        for rid in (row["source_run_id"],row["comparison_run_id"]):
            self.assertEqual(references(self,NOVASHOP,[rid],[dict(self.evidence[0],run_id=rid)]),[])
        self.assertEqual(references(self,NOVASHOP,self.current,[dict(self.evidence[0],occurred_at="2025-01-01T00:00:00Z")]),[])
    def test_novashop_prior_evidence_under_fresh_run(self):
        row=self.save_novashop()
        for item in row["original_evidence"]+row["comparison_evidence"]:
            for sha in (item["payload_hash"],"f"*64):
                with self.subTest(item=item,sha=sha):
                    replay=dict(self.evidence[0],evidence_id=item["evidence_id"],payload_hash=sha)
                    self.assertEqual(references(self,NOVASHOP,self.current,self.evidence+[replay]),[])

    def test_novashop_unbound_current_evidence(self):
        self.save_novashop()
        ref=self.evidence[0]
        for refs in ([ref,ref],[dict(ref,run_id="RUN-"+"F"*16)],
                     [dict(ref,evidence_id="")],[dict(ref,payload_hash=None)],
                     [{"occurred_at":ref["occurred_at"]}]):
            with self.subTest(refs=refs),self.assertRaises(ValueError):
                references(self,NOVASHOP,self.current,refs)

    def test_novashop_unattested_rejected(self):
        self.save_novashop(model_attestations=[])
        with self.assertRaises(ValueError):references(self,NOVASHOP,self.current,self.evidence)
    def test_prepare_and_wire_reference_namespace(self):
        fixture=rag_tests.RagModelTest();fixture.setUp()
        ref={"citation_id":"REF-"+"f"*64,"run_id":"RUN-"+"A"*16,"reference_id":"LEARN-"+"a"*64,
             "version":1,"sha256":"b"*64,"resource":"example","excerpt":"Prior LAB reference only.","observed_evidence":False}
        with patch("rag_model_advisory.learned_references",return_value=[ref]) as lookup:
            context=prepare(fixture.history,fixture.clock)
        self.assertTrue(lookup.called)
        self.assertIn(ref,context["candidates"][0]["reference_context"])
        self.assertNotIn(ref["citation_id"],context["candidates"][0]["evidence_ids"])
        wire,maps,_=wire_projection(context)
        self.assertTrue(maps["reference_ids"][ref["citation_id"]].startswith("R"))
        self.assertNotIn(ref["reference_id"],str(wire))

if __name__=="__main__":unittest.main()
