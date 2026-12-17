"""Cross-domain source qualification using real ingestion, Twin and correlation.

All input signals are modeled fixtures. No persisted Core, real AI, Worker,
independent Verify or L4 qualification is claimed by this campaign.
"""
import json
import os
from collections import Counter
from pathlib import Path
import unittest

from enterprise_catalog_v2 import SCENARIOS, batch
from enterprise_context import P, digest
from enterprise_correlation import preview
from ingestion_demo import ingest
from test_enterprise_catalog_v2 import expanded_graph

STAMP="2026-01-01T10:00:00Z"


class MultidomainCampaign(unittest.TestCase):
    def setUp(self):
        self.graph=expanded_graph()
        self.records=[record for scenario in SCENARIOS
                      for record in batch(scenario[0],1,STAMP)]

    def test_simultaneous_campaign_dedup_and_topology(self):
        rows=self.records
        expected=Counter(r["resource"] for r in rows)
        self.assertEqual(len(rows),64)
        self.assertEqual(len(expected),12)
        # Repeated delivery and out-of-order arrival must preserve identity.
        delivery=list(reversed(rows))+rows[::8]
        result=ingest(delivery)
        self.assertEqual(result["ingestion"]["unique"],len(rows))
        self.assertEqual({i["resource"]:i["alert_count"] for i in result["incidents"]},dict(expected))
        self.assertTrue(all(i["rca"]["status"]=="UNKNOWN" and i["policy"]=="DENY"
                            and i["production_authorized"] is False for i in result["incidents"]))
        actual=preview(delivery,self.graph)
        clean=preview(rows,self.graph)
        self.assertEqual(actual["groups"],clean["groups"])
        self.assertEqual(actual["candidates"],clean["candidates"])
        self.assertEqual(actual["unique"],len(rows))
        self.assertEqual({g["resource"]:g["event_count"] for g in actual["groups"]},dict(expected))
        self.assertEqual(len({g["candidate_group_id"] for g in actual["groups"]}),len(expected))
        edges={(c["dependent_resource"],c["dependency_resource"]) for c in actual["candidates"]}
        self.assertIn((P+"LB-PAR",P+"DNS-PAR"),edges)
        self.assertIn((P+"POD-PAY",P+"REGISTRY-PAR"),edges)
        self.assertNotIn((P+"DNS-PAR",P+"OBJECT-LYO"),edges)
        self.assertFalse(actual["causality_established"])
        self.assertFalse(actual["incidents_created"])
        self.assertFalse(actual["production_authorized"])
        self.assertEqual(actual["operational_decision"],"DENY")
        report={"classification":"MODELED_MULTIDOMAIN_SOURCE_CONTRACT",
                "source_sha":os.environ.get("GITHUB_SHA"),
                "result":"PASS","scenario_count":len(SCENARIOS),
                "asset_count":len(expected),"input_signals":len(delivery),
                "unique_signals":actual["unique"],"correlation_groups":len(actual["groups"]),
                "dependency_candidates":actual["candidate_count"],
                "topology_sha256":actual["graph_sha256"],
                "group_sha256":digest(actual["groups"]),
                "asset_groups":[{"resource":g["resource"],"asset_type":self.graph.nodes[g["resource"]]["type"],
                                 "signal_count":g["event_count"]} for g in actual["groups"]],
                "core_persistence":"NOT_RUN","real_ai":"NOT_RUN","worker":"NOT_RUN",
                "independent_verify":"NOT_RUN","learn":"NOT_RUN","production_authorized":False}
        path=os.environ.get("AIOPS_MULTIDOMAIN_REPORT")
        if path:
            Path(path).write_text(json.dumps(report,indent=2,sort_keys=True)+"\n")

    def test_unclassified_signal_remains_noncausal(self):
        unknown={"id":"unclassified-telemetry-1","kind":"log","source":"lab-monitor",
                 "resource":P+"DB-HR","severity":"warning","tenant":"synthetic-demo",
                 "synthetic":True,"enterprise":{"asset_id":P+"DB-HR","occurred_at":STAMP,
                 "message":"Unclassified service symptom"}}
        result=ingest(self.records+[unknown])
        incident=next(i for i in result["incidents"] if i["resource"]==unknown["resource"])
        self.assertEqual(incident["rca"]["status"],"UNKNOWN")
        self.assertEqual(incident["policy"],"DENY")
        projected=preview(self.records+[unknown],self.graph)
        self.assertFalse(projected["causality_established"])
        self.assertFalse(projected["production_authorized"])
        self.assertTrue(any(g["resource"]==unknown["resource"] for g in projected["groups"]))

    def test_mixed_batch_rejects_foreign_and_conflicting_signal(self):
        rows=self.records
        with self.assertRaises(ValueError):
            preview(rows+[dict(rows[0],tenant="foreign")],self.graph)
        with self.assertRaises(ValueError):
            preview(rows+[dict(rows[0],severity="warning")],self.graph)


if __name__=="__main__":
    unittest.main()
