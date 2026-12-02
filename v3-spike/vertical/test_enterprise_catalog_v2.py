import unittest,re
from pathlib import Path
from enterprise_context import Graph,P,normalize
from enterprise_catalog_v2 import ASSETS,EDGES,SCENARIOS,describe,batch
from test_enterprise_context import graph
from ingestion_demo import ingest

def expanded_graph():
    base=graph()
    sql=(Path(__file__).resolve().parent.parent/"kit"/"poc-seed-expanded.sql").read_text()
    nodes=[{"node_id":i,"type":k,"name":n,"site":s} for i,k,n,s in re.findall(r"\('([^']+)','([^']+)','([^']+)','([^']+)'\)",sql)]
    edges=[{"source_id":a,"target_id":b,"relation_type":r} for a,b,r in re.findall(r"\('EDGE-CI-V2-\d+','([^']+)','([^']+)','([^']+)',1\)",sql)]
    return Graph({"nodes":list(base.nodes.values())+nodes,"edges":[{"source_id":a,"target_id":b,"relation_type":r} for a,b,r in base.edges]+edges})

class ExpandedTest(unittest.TestCase):
    def test_seed_and_catalog(self):
        g=expanded_graph();d=describe(g)
        self.assertEqual(len(g.nodes),46)
        self.assertEqual(len(g.edges),78)
        self.assertEqual(len(d["scenarios"]),16)
        self.assertEqual(len({r["asset_type"] for r in d["scenarios"]}),12)
        self.assertTrue(all(r["resolution_status"]=="DOCUMENTED_ONLY" and r["action_authorized"] is False for r in d["scenarios"]))
        self.assertEqual(g.scope(P+"DNS-PAR")["applications"],{P+"APP-PAY"})
        self.assertEqual(g.scope(P+"QUEUE-CRM")["applications"],{P+"APP-CRM"})
    def test_all_scenarios_ingest(self):
        g=expanded_graph()
        for row in SCENARIOS:
            rows=batch(row[0],1,"2026-01-01T10:00:00Z")
            for r in rows:g.validate_signal(r["resource"],normalize(r["enterprise"],r["kind"]))
            result=ingest(rows)
            self.assertEqual(len(result["incidents"]),1)
            self.assertEqual(result["incidents"][0]["alert_count"],4)
            self.assertTrue(all("observation" not in e for e in result["incidents"][0]["evidence"]))
    def test_all_scenarios_bind_to_run_and_verified_evidence(self):
        from enterprise_context import digest
        from enterprise_scenario_crosswalk import LINKS
        g=expanded_graph()
        for row in SCENARIOS:
            records=batch(row[0],1,"2026-01-01T10:00:00Z")
            signals=ingest(records)["incidents"][0]["evidence"]
            evidence=[{"evidence_id":"E-"+str(i),"payload_hash":digest(sig)} for i,sig in enumerate(signals)]
            details={"root":records[0]["resource"],"run_id":"RUN-CI-V2","policy":"DENY",
                     "production_authorized":False,"evidence":evidence,
                     "verified_signals":[{**e,"signal":s} for e,s in zip(evidence,signals)]}
            run={"run_id":"RUN-CI-V2","incident_id":"INC-CI-V2"}
            binding=g.project(details,run)["scenario_bindings"][0]
            self.assertEqual(binding["run_id"],run["run_id"])
            self.assertEqual(binding["incident_id"],run["incident_id"])
            self.assertEqual(binding["related_incident_type"],LINKS.get(row[0]))
            self.assertEqual({(p["evidence_id"],p["payload_hash"]) for p in binding["phases"]},
                             {(e["evidence_id"],e["payload_hash"]) for e in evidence})
            self.assertEqual(binding["state"],"COMPLETE_MODELED_WINDOW")
            self.assertIs(binding["observed_outage_established"],False)
    def test_missing_and_foreign(self):
        g=expanded_graph()
        rows=batch("DNS_FAILURE",1,"2026-01-01T10:00:00Z")
        with self.assertRaises(ValueError):g.validate_signal(P+"CACHE-PAY",rows[0]["enterprise"])
        raw=rows[0]["enterprise"]
        with self.assertRaises(ValueError):normalize(dict(raw,scenario=dict(raw["scenario"],classification="MEASURED")),"metric")
        missing=(P+"LB-PAR",P+"DNS-PAR","requires")
        self.assertIn(missing,g.edges)
        incomplete=Graph({"nodes":list(g.nodes.values()),"edges":[
            {"source_id":a,"target_id":b,"relation_type":r}
            for a,b,r in g.edges if (a,b,r)!=missing]})
        self.assertNotIn(P+"DNS-PAR",incomplete.forward({P+"LB-PAR"},"requires"))
        self.assertIn(P+"DNS-PAR",g.forward({P+"LB-PAR"},"requires"))
        with self.assertRaises(ValueError):describe(incomplete)
    def test_legacy_unchanged(self):
        from enterprise_scenarios import CATALOG
        self.assertEqual(len(CATALOG),16)
        self.assertEqual(len(graph().nodes),34)
if __name__=="__main__":unittest.main()
