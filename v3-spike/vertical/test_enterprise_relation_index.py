"""Verify indexed traversal against the original edge-scan semantics."""
import unittest
from enterprise_context import Graph, P, ROOT, CHILD, REL

class RelationIndexTests(unittest.TestCase):
    def test_equivalence(self):
        nodes=[(ROOT,"service"),(CHILD,"service"),(P+"COMPANY","enterprise"),
               (P+"APP-PAY","application"),(P+"DB-PAY","database"),
               (P+"STORAGE-PAR","storage"),(P+"APP-HR","application"),
               (P+"DB-HR","database"),(P+"STORAGE-LYO","storage")]
        edges=[("APP-PAY","DB-PAY"),("DB-PAY","STORAGE-PAR"),
               ("APP-HR","DB-HR"),("DB-HR","STORAGE-LYO")]
        graph=Graph({"nodes":[{"node_id":i,"type":t,"name":i,"site":"LAB"} for i,t in nodes],
                     "edges":[{"source_id":P+a,"target_id":P+b,"relation_type":"requires"} for a,b in edges]})
        for rel in list(REL)+["unknown"]:
            for ids in [set(),set(graph.nodes),{P+"UNKNOWN"}]+[{n} for n in graph.nodes]:
                self.assertEqual(graph.forward(ids,rel),{b for a,b,r in graph.edges if a in ids and r==rel})
                self.assertEqual(graph.reverse(ids,rel),{a for a,b,r in graph.edges if b in ids and r==rel})
        self.assertEqual(graph.scope(P+"STORAGE-PAR")["applications"],{P+"APP-PAY"})
        result=graph.reverse({P+"STORAGE-PAR"},"requires")
        result.clear()
        self.assertEqual(graph.reverse({P+"STORAGE-PAR"},"requires"),{P+"DB-PAY"})


    def test_relation_snapshot_cannot_diverge(self):
        raw = {"nodes": [{"node_id": i, "type": t, "name": i, "site": "LAB"}
                         for i,t in [(ROOT,"service"),(CHILD,"service"),(P+"COMPANY","enterprise"),
                                     (P+"APP-PAY","application"),(P+"DB-PAY","database"),
                                     (P+"STORAGE-PAR","storage")]],
               "edges": [{"source_id": P+a, "target_id": P+b, "relation_type": "requires"}
                         for a,b in [("APP-PAY","DB-PAY"),("DB-PAY","STORAGE-PAR")]]}
        graph = Graph(raw)
        with self.assertRaises(AttributeError):
            graph.edges.append((P+"APP-PAY", P+"STORAGE-PAR", "requires"))
        with self.assertRaises(AttributeError):
            graph.edges = ()
        raw["edges"].clear()
        self.assertEqual(len(graph.edges), 2)
        self.assertEqual(graph.forward({P+"APP-PAY"}, "requires"), {P+"DB-PAY"})
        self.assertEqual(graph.reverse({P+"STORAGE-PAR"}, "requires"), {P+"DB-PAY"})
        self.assertEqual(graph.scope(P+"STORAGE-PAR")["applications"], {P+"APP-PAY"})
