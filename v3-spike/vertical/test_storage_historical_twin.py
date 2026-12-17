"""Synthetic topology regression derived from historical PR #50."""
import unittest
from enterprise_context import Graph, P, ROOT, CHILD

def graph_fixture():
    # Existing canonical types and roots; no new graph engine.
    nodes=[(ROOT,"service"),(CHILD,"service"),(P+"COMPANY","enterprise"),
           (P+"APP-PAY","application"),(P+"APP-HR","application"),
           (P+"DB-PAY","database"),(P+"DB-HR","database"),
           (P+"STORAGE-PAR","storage"),(P+"STORAGE-LYO","storage"),
           (P+"NET-PAR","network"),(P+"WAN","network")]
    edges=[("APP-PAY","DB-PAY","requires"),("DB-PAY","STORAGE-PAR","requires"),
           ("APP-HR","DB-HR","requires"),("DB-HR","STORAGE-LYO","requires"),
           ("NET-PAR","WAN","requires")]
    return {"nodes":[{"node_id":i,"type":t,"name":i,"site":"LAB"} for i,t in nodes],
            "edges":[{"source_id":P+a,"target_id":P+b,"relation_type":r} for a,b,r in edges]}

class HistoricalStorageTwinTests(unittest.TestCase):
    def test_storage_exposure_is_scoped(self):
        g=Graph(graph_fixture())
        self.assertEqual(g.scope(P+"STORAGE-PAR")["applications"],{P+"APP-PAY"})
        self.assertEqual(g.scope(P+"STORAGE-LYO")["applications"],{P+"APP-HR"})
    def test_missing_dependency_does_not_infer_impact(self):
        raw=graph_fixture()
        raw["edges"].pop(1)
        self.assertEqual(Graph(raw).scope(P+"STORAGE-PAR")["applications"],set())
    def test_invalid_edge_rejected(self):
        raw=graph_fixture()
        raw["edges"].append({"source_id":P+"STORAGE-PAR","target_id":P+"NET-PAR","relation_type":"requires"})
        with self.assertRaises(ValueError):
            Graph(raw)
