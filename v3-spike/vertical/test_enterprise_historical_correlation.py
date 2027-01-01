import unittest
from enterprise_context import P
from enterprise_historical_correlation import historical_preview,reconstruct
from ingestion_demo import ingest
from test_enterprise_context import graph
from test_enterprise_correlation import row,T

A="RUN-"+"A"*16
B="RUN-"+"B"*16
def fixture(rid,raw,eid):
    signal=ingest([raw])["incidents"][0]["evidence"][0]
    ref={"evidence_id":eid,"payload_hash":"a"*64}
    return ({"run":{"run_id":rid,"mode":"DEMO","incident_id":"INC-CI-INGEST-"+rid[-1].lower()*32}},
            {"run_id":rid,"root":raw["resource"],"classification":"SYNTHETIC_LAB_CONTEXT",
             "production_authorized":False,"evidence":[ref],"verified_signals":[{**ref,"signal":signal}]})

class HistoricalCorrelationTest(unittest.TestCase):
    def setUp(self):
        self.raw_a=row("wan",P+"WAN",T)
        self.raw_b=row("lyon",P+"NET-LYO","2026-01-01T09:00:01Z")
        self.runs={A:fixture(A,self.raw_a,"E1"),B:fixture(B,self.raw_b,"E2")}
    def result(self,ids=None):return historical_preview(ids or [A,B],120,graph(),self.runs.__getitem__)
    def test_exact_sources_and_order(self):
        d=self.result()
        self.assertEqual(d,self.result([B,A]))
        self.assertEqual(d["candidate_count"],1)
        self.assertEqual(d["verified_evidence_count"],2)
        refs=[r for g in d["groups"] for s in g["signals"] for r in s["evidence_refs"]]
        self.assertEqual({(r["run_id"],r["evidence_id"]) for r in refs},{(A,"E1"),(B,"E2")})
        self.assertFalse(d["incidents_created"])
    def test_hash_reproduction_and_bad_runs(self):
        sig=self.runs[A][1]["verified_signals"][0]["signal"]
        self.assertEqual(reconstruct(sig,self.raw_a["resource"]),self.raw_a)
        with self.assertRaises(ValueError):reconstruct(dict(sig,sha256="0"*64),self.raw_a["resource"])
        for ids in ([A,A],[A],["foreign",B]):
            with self.assertRaises(ValueError):self.result(ids)
        self.runs[B][0]["run"]["mode"]="LIVE"
        with self.assertRaises(ValueError):self.result()
    def test_duplicate_signal_keeps_provenance(self):
        self.runs[B]=fixture(B,self.raw_a,"E2")
        d=self.result()
        self.assertEqual(d["unique"],1)
        self.assertEqual(len(d["groups"][0]["signals"][0]["evidence_refs"]),2)
        self.assertFalse(d["groups"][0]["independent_sources_verified"])
    def test_isolate_diagnostic_evidence(self):
        from test_enterprise_datacenter_scenarios import graph as dc_graph, batch
        for case, key in (("SITE_POWER_LOSS", "cascade_reviews"),
                          ("OBJECT_AUTH_FAILURE", "storage_reviews")):
            rows = batch(case, 1, T)
            runs = {A: fixture(A, rows[0], "E1"), B: fixture(B, rows[1], "E2")}
            result = historical_preview([B, A], 120, dc_graph(), runs.__getitem__)
            self.assertEqual([r["run_id"] for r in result[key]], [A, B])
            for review in result[key]:
                self.assertEqual(review["indicator"], "UNKNOWN")
                sample, = review["evidence"]
                ref, = sample["evidence_refs"]
                self.assertEqual(ref["run_id"], review["run_id"])

    def test_two_complete_runs_do_not_form_a_cascade(self):
        from test_enterprise_datacenter_scenarios import graph as dc_graph, batch
        runs = {}
        for rid, rows in ((A, batch("SITE_POWER_LOSS", 1, T)),
                          (B, batch("ESXI_HOST_DOWN", 2, "2026-01-01T09:01:00Z"))):
            core, details = fixture(rid, rows[0], rid+"0")
            _, extra = fixture(rid, rows[1], rid+"1")
            for key in ("evidence", "verified_signals"):
                details[key].extend(extra[key])
            runs[rid] = core, details
        result = historical_preview([A, B], 120, dc_graph(), runs.__getitem__)
        self.assertEqual(len(result["cascade_reviews"]), 2)
        for review in result["cascade_reviews"]:
            self.assertNotEqual(review["indicator"], "UNKNOWN")
            self.assertFalse(review["upstream_candidates"])

    def test_precedents_only_before_current_baseline(self):
        from test_enterprise_datacenter_scenarios import graph as dc_graph, batch
        for kind, key in (("OBJECT_AUTH_FAILURE", "storage_reviews"),
                          ("NEUTRON_NETWORK_FAILURE", "cascade_reviews")):
            runs = {}
            for rid, tick, at in ((B, 1, T), (A, 2, "2026-01-01T09:02:00Z")):
                first, second = batch(kind, tick, at)[:2]
                core, details = fixture(rid, first, rid+"0")
                _, extra = fixture(rid, second, rid+"1")
                for field in ("evidence", "verified_signals"):
                    details[field].extend(extra[field])
                runs[rid] = core, details
            result = historical_preview([B, A], 120, dc_graph(), runs.__getitem__)
            current, earlier = result[key]
            self.assertEqual(earlier["precedents"], [])
            prior, = current["precedents"]
            self.assertEqual(prior["run_id"], B)
            self.assertEqual([r["run_id"] for r in prior["evidence_refs"]], [B, B])
            self.assertEqual(current["check_priority"], earlier["check_priority"])
            self.assertFalse(current["causality_established"])

if __name__=="__main__":unittest.main()
