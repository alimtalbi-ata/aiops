import unittest
from enterprise_seed import generate
from enterprise_context import Graph, digest

class EnterpriseSeedTests(unittest.TestCase):
    def test_reproducibility(self):
        a=generate(42,4,3)
        self.assertEqual(a,generate(42,4,3))
        self.assertEqual(a["sha256"],digest(a["graph"]))
        self.assertFalse(a["production_authorized"])
        self.assertEqual(a["operational_decision"],"DENY")
        self.assertEqual(len(Graph(a["graph"]).nodes),59)

    def test_seed_varies_edges_not_identity(self):
        results=[generate(i,5,2)["graph"] for i in range(12)]
        self.assertTrue(all(g["nodes"]==results[0]["nodes"] for g in results))
        self.assertGreater(len({digest(g["edges"]) for g in results}),1)

    def test_bounds(self):
        for args in [(True,2,3),(1,0,3),(1,6,3),(1,5,8),(1,2,0)]:
            with self.assertRaises(ValueError):
                generate(*args)
