"""Actual validators, modeled inputs; no external service or vendor operation."""
import re,unittest
from copy import deepcopy
from pathlib import Path
from enterprise_context import Graph,P,normalize,digest
from enterprise_catalog_v2 import describe as describe_v2
from enterprise_datacenter_scenarios import ASSETS,EDGES,SCENARIOS,batch,describe,definitions
from enterprise_catalog_contract import catalog_projection
from ingestion_demo import ingest
from test_enterprise_catalog_v2 import expanded_graph

def graph(*,include_facilities=True,include_storage=True):
    base=expanded_graph()
    sql=(Path(__file__).resolve().parent.parent/"kit"/"poc-seed-datacenter.sql").read_text()
    nodes=[{"node_id":i,"type":k,"name":n,"site":s} for i,k,n,s in re.findall(r"\('([^']+)','([^']+)','([^']+)','([^']+)'\)",sql)]
    edges=[{"source_id":a,"target_id":b,"relation_type":rel} for a,b,rel in re.findall(r"\('EDGE-CI-DC-\d+','([^']+)','([^']+)','([^']+)',1\)",sql)]
    if not include_facilities:
        from enterprise_datacenter_scenarios import FACILITIES_ASSETS
        facility_ids={P+row[0] for row in FACILITIES_ASSETS}
        nodes=[n for n in nodes if n["node_id"] not in facility_ids]
        edges=[e for e in edges if e["source_id"] not in facility_ids and e["target_id"] not in facility_ids]
    if not include_storage:
        from enterprise_datacenter_scenarios import STORAGE_ASSETS
        storage_ids={P+row[0] for row in STORAGE_ASSETS}
        nodes=[n for n in nodes if n["node_id"] not in storage_ids]
        edges=[e for e in edges if e["source_id"] not in storage_ids and e["target_id"] not in storage_ids]
    return Graph({"nodes":list(base.nodes.values())+nodes,"edges":[{"source_id":a,"target_id":b,"relation_type":rel} for a,b,rel in base.edges]+edges})

class DatacenterTests(unittest.TestCase):
    def test_inventory_and_catalog(self):
        g=graph()
        self.assertEqual(len(g.nodes),64)
        self.assertEqual(len(g.edges),115)
        self.assertEqual(len(describe_v2(g)["scenarios"]),16)
        result=describe(g)
        self.assertEqual(len(result["items"]),27)
        self.assertEqual(catalog_projection()["datacenter_scenarios"],definitions())
        self.assertEqual({r["domain"] for r in result["items"]},{"virtualization","cloud","storage","loadbalancing","security","facilities"})
        for r in result["items"]:
            self.assertTrue(r["potential_applications"])
            self.assertFalse(r["measurement_performed"])
            self.assertFalse(r["action_authorized"])
            self.assertIsNone(r["worker_submission"])
        with self.assertRaises((ValueError,KeyError)):describe(expanded_graph())
    def test_ingestion_and_projection(self):
        g=graph()
        for row in SCENARIOS:
            with self.subTest(scenario=row[0]):
                records=batch(row[0],1,"2026-01-01T10:00:00Z")
                root=records[0]["resource"]
                for r in records:g.validate_signal(root,normalize(r["enterprise"],r["kind"]))
                result=ingest(records)
                self.assertEqual(len(result["incidents"]),1)
                signals=result["incidents"][0]["evidence"]
                self.assertEqual(len(signals),4)
                refs=[{"evidence_id":"E-"+str(i),"payload_hash":digest(sig)} for i,sig in enumerate(signals)]
                details={"root":root,"run_id":"RUN-CI-DC","policy":"DENY","production_authorized":False,"evidence":refs,
                         "verified_signals":[{**e,"signal":s} for e,s in zip(refs,signals)]}
                run={"run_id":"RUN-CI-DC","incident_id":"INC-CI-DC"}
                b=g.project(details,run)["scenario_bindings"][0]
                self.assertEqual(b["related_incident_type"],row[0])
                self.assertEqual(b["state"],"COMPLETE_MODELED_WINDOW")
                self.assertEqual(len(b["phases"]),4)
                self.assertEqual(b["binding_sha256"],digest({k:v for k,v in b.items() if k!="binding_sha256"}))
                self.assertFalse(b["measurement_performed"])
                self.assertFalse(b["production_authorized"])
                self.assertFalse(b["observed_outage_established"])
                bad=deepcopy(records[0]);bad["enterprise"]["scenario"]["value"]=True
                with self.assertRaises(ValueError):normalize(bad["enterprise"],"metric")
                with self.assertRaises(ValueError):g.validate_signal(P+"DB-PAY",records[0]["enterprise"])
    def test_facilities_chain_and_conservative_exposure(self):
        from enterprise_datacenter_scenarios import FACILITIES_ASSETS,FACILITIES_EDGES,FACILITIES_SCENARIOS
        from incident_adapter_contract import INCIDENT_TYPES,KNOWN_LAB_CANDIDATES
        g=graph()
        legacy=graph(include_facilities=False,include_storage=False)
        self.assertEqual((len(legacy.nodes),len(legacy.edges)),(52,90))
        chain=["APP-PAY","ESXI-PAR","PSU-PAR","PDU-PAR","UPS-PAR","SITEPOWER-PAR"]
        for a,b in zip(chain,chain[1:]):
            self.assertIn((P+a,P+b,"requires"),g.edges)
        for root,_,_,_ in FACILITIES_ASSETS:
            scope=g.scope(P+root)
            self.assertEqual(scope["applications"],{P+"APP-PAY"})
            self.assertNotIn(P+"APP-HR",scope["applications"])
            exposure=g.synthetic_exposure(P+root)
            self.assertFalse(exposure["observed_outage_established"])
            self.assertFalse(exposure["causality_established"])
        for row in FACILITIES_SCENARIOS:
            self.assertIn(row[0],INCIDENT_TYPES)
            self.assertNotIn(row[0],KNOWN_LAB_CANDIDATES)
        nodes=list(g.nodes.values())
        edges=[{"source_id":a,"target_id":b,"relation_type":rel} for a,b,rel in g.edges
               if (a,b,rel)!=(P+"UPS-PAR",P+"SITEPOWER-PAR","requires")]
        with self.assertRaises(ValueError):describe(Graph({"nodes":nodes,"edges":edges}))
        edges.append({"source_id":P+"APP-HR","target_id":P+"UPS-PAR","relation_type":"requires"})
        with self.assertRaises(ValueError):Graph({"nodes":nodes,"edges":edges})
    def test_complete_storage_coverage_scoped_dependencies_and_no_action(self):
        from enterprise_datacenter_scenarios import STORAGE_ASSETS,STORAGE_EDGES,STORAGE_SCENARIOS
        from storage_vendor_catalog import storage_catalog
        from incident_adapter_contract import INCIDENT_TYPES,KNOWN_LAB_CANDIDATES
        g=graph()
        canonical={r["canonical_incident_type"] for r in storage_catalog()["incidents"]}
        mapped={r["scenario_id"] for r in describe(g)["items"] if r["scenario_id"] in canonical}
        self.assertEqual(len(canonical),16)
        self.assertEqual(mapped,canonical)
        self.assertEqual(len(STORAGE_SCENARIOS),13)
        self.assertTrue(canonical<=INCIDENT_TYPES)
        self.assertFalse(canonical & set(KNOWN_LAB_CANDIDATES))
        self.assertEqual((len(graph(include_storage=False).nodes),len(graph(include_storage=False).edges)),(57,100))
        for root,_,_,site in STORAGE_ASSETS:
            scope=g.scope(P+root)
            self.assertEqual(scope["applications"],{P+("APP-PAY" if site=="PAR" else "APP-HR")})
            exposure=g.synthetic_exposure(P+root)
            self.assertFalse(exposure["observed_outage_established"])
            self.assertFalse(exposure["causality_established"])
        for a,b,relation in STORAGE_EDGES:
            self.assertIn((P+a,P+b,relation),g.edges)
        nodes=list(g.nodes.values())
        edges=[{"source_id":a,"target_id":b,"relation_type":rel} for a,b,rel in g.edges
               if (a,b,rel)!=(P+"OBJBUCKET-LYO",P+"OBJENDPOINT-LYO","requires")]
        with self.assertRaises(ValueError):describe(Graph({"nodes":nodes,"edges":edges}))
        edges.append({"source_id":P+"APP-PAY","target_id":P+"NASNODE-LYO","relation_type":"requires"})
        with self.assertRaises(ValueError):Graph({"nodes":nodes,"edges":edges})
    def test_modeled_only_new_roots(self):
        g=graph()
        for root,_,_,_ in ASSETS:
            with self.assertRaises(ValueError):g.validate_signal(P+root,{"asset_id":P+root,"occurred_at":"2026-01-01T10:00:00Z"})
if __name__=="__main__":unittest.main()
