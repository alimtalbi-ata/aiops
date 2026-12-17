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
        self.assertEqual(len(Graph(a["graph"]).nodes),63)

    def test_seed_varies_edges_not_identity(self):
        results=[generate(i,5,2)["graph"] for i in range(12)]
        self.assertTrue(all(g["nodes"]==results[0]["nodes"] for g in results))
        self.assertGreater(len({digest(g["edges"]) for g in results}),1)

    def test_bounds(self):
        for args in [(True,2,3),(1,0,3),(1,6,3),(1,5,8),(1,2,0)]:
            with self.assertRaises(ValueError):
                generate(*args)

    def test_dynamic_exposure_does_not_grant_admission(self):
        graph=Graph(generate(42,2,3)["graph"])
        root="NODE-CI-ENT-SITE-00-STORAGE"
        result=graph.synthetic_exposure(root)
        self.assertEqual(result["potential_exposure"]["applications"],
                         ["NODE-CI-ENT-SITE-00-APP-%02d"%i for i in range(3)])
        self.assertFalse(result["observed_outage_established"])
        self.assertFalse(result["production_authorized"])
        self.assertEqual(result["operational_decision"],"DENY")
        with self.assertRaises(ValueError):
            graph.scope(root)
        with self.assertRaises(ValueError):
            graph.validate_signal(root,{"asset_id":root})

    def test_compute_and_wan_exposure(self):
        graph=Graph(generate(42,4,3)["graph"])
        for suffix,count in [("COMPUTE",3),("NET",12)]:
            result=graph.synthetic_exposure("NODE-CI-ENT-SITE-00-"+suffix)
            self.assertEqual(len(result["potential_exposure"]["applications"]),count)
            self.assertEqual(result["operational_decision"],"DENY")
