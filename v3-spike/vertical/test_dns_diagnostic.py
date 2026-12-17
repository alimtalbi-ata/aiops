import unittest
from copy import deepcopy
from lab_dns_fixture import campaign
from dns_measurement import ROOT,record
from ingestion_demo import ingest
from dns_diagnostic import diagnose
from enterprise_context import digest
from test_enterprise_catalog_v2 import expanded_graph

class DNSDiagnosticTest(unittest.TestCase):
    def setUp(self):
        r=campaign()
        self.graph=expanded_graph()
        self.rid="RUN-"+"A"*16
        self.core={"production_authorized":False,"run":{"run_id":self.rid,"incident_id":"INC-CI-INGEST-"+"a"*32,"mode":"DEMO","status":"CREATED"}}
        self.signals=ingest([record(r["target_id"],"baseline",r["baseline"],"2026-01-01T10:00:00Z"),
                             record(r["target_id"],"incident",r["incident"],"2026-01-01T10:00:01Z")])["incidents"][0]["evidence"]
        self.rows=[{"evidence_id":"EVD-"+str(i),"payload_hash":digest(s),"signal":s} for i,s in enumerate(self.signals)]
    def read(self,rows=None):
        rows=self.rows if rows is None else rows
        return diagnose(self.core,{"classification":"SYNTHETIC_LAB_CONTEXT","run_id":self.rid,"root":ROOT,"production_authorized":False,
            "policy":"DENY","verified_signals":rows,"evidence":[{k:r[k] for k in ("evidence_id","payload_hash")} for r in rows]},self.graph)
    def test_candidate(self):
        r=self.read()
        self.assertEqual(r["state"],"CANDIDATE_ONLY")
        self.assertEqual(r["candidate"]["incident_failure_rate_pct"],100)
        self.assertEqual(r["potential_applications"],["NODE-CI-ENT-APP-PAY"])
        self.assertFalse(r["action_authorized"])
        self.assertFalse(r["llm_inference_performed"])
        self.assertEqual(r["root_cause"],"UNKNOWN")
    def test_missing_phase_abstains(self):
        self.assertEqual(self.read(self.rows[:1])["state"],"UNKNOWN")
    def test_other_error_abstains(self):
        rows=deepcopy(self.rows)
        row=next(x for x in rows if x["signal"]["enterprise"]["dns_measurement"]["phase"]=="incident")
        for sample in row["signal"]["enterprise"]["dns_measurement"]["window"]["samples"]:sample["status"]="TIMEOUT"
        self.assertEqual(self.read(rows)["reason"],"OTHER_OR_MIXED_DNS_RESPONSES")
    def test_same_time_abstains(self):
        rows=deepcopy(self.rows)
        for row in rows:row["signal"]["enterprise"]["occurred_at"]="2026-01-01T10:00:00Z"
        self.assertEqual(self.read(rows)["reason"],"UNVERIFIED_TEMPORAL_ORDER")
    def test_foreign_target_rejected(self):
        rows=deepcopy(self.rows)
        m=rows[0]["signal"]["enterprise"]["dns_measurement"]
        m["target"]="b"*32
        rows[0]["signal"]["event_id"]="dns-"+m["target"]+"-"+m["phase"]
        with self.assertRaises(ValueError):self.read(rows)
    def test_foreign_mode_rejected(self):
        self.core["run"]["mode"]="LIVE"
        with self.assertRaises(ValueError):self.read()
if __name__=="__main__":unittest.main()
