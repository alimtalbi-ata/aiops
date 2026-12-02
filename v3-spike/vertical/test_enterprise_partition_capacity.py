import unittest
from enterprise_partition_capacity import measure
from poc_partition_capacity import partitions,partition_rows
from test_enterprise_datacenter_scenarios import graph

class PartitionTests(unittest.TestCase):
    def test_scoped_counts_and_identical_local_refs(self):
        g=graph();rows=partition_rows(0)
        single=measure([("PART-0000",g,rows)],through_tick=4)
        pair=measure([("PART-0000",g,rows),("PART-0001",g,rows)],through_tick=4)
        self.assertEqual(pair["totals"]["unique"],2*single["totals"]["unique"])
        self.assertEqual(pair["duplicates"],2*single["duplicates"])
        self.assertEqual(pair["partition_summary"][0]["projection_sha256"],pair["partition_summary"][1]["projection_sha256"])
        self.assertNotEqual(pair["scope_sha256"],single["scope_sha256"])
        self.assertFalse(pair["tenant_acl_qualified"])
    def test_order_invariance(self):
        rows=list(partitions(3))
        a=measure(rows,through_tick=4);b=measure(reversed(rows),through_tick=4)
        for k in ("totals","review_counts","partition_summary","scope_sha256"):self.assertEqual(a[k],b[k])
    def test_duplicate_partition_denied(self):
        g=graph();rows=partition_rows(0)
        with self.assertRaises(ValueError):measure([("PART-0000",g,rows)]*2,through_tick=4)
    def test_unknown_partition_denied(self):
        with self.assertRaises(ValueError):measure([("tenant-real",graph(),partition_rows(0))],through_tick=4)
    def test_foreign_resource_denied(self):
        rows=partition_rows(0);rows[0]["resource"]="NODE-CI-ENT-FOREIGN"
        with self.assertRaises(ValueError):measure([("PART-0000",graph(),rows)],through_tick=4)
    def test_empty_denied(self):
        with self.assertRaises(ValueError):measure([],through_tick=4)
    def test_legacy_six_scenarios_numeric_only(self):
        from enterprise_legacy_observation_review import review_legacy,PAIRS,LIMITS
        g=graph()
        self.assertEqual(len(PAIRS),6)
        rows=[{"resource":resource,"metric":metric,"unit":LIMITS[metric][0],"tick":4,
            "occurred_at":"2026-01-01T09:04:00Z","value":LIMITS[metric][2]+1,
            "classification":"MODEL_GENERATED_OBSERVATION","production_authorized":False}
            for resource,metric in sorted(PAIRS)]
        out=review_legacy(rows,g,through_tick=4)
        self.assertEqual(out["counts"]["UNCORROBORATED_MODELED_ALERT"],6)
        self.assertTrue(all(a["user_id"] is None and a["application_id"] is None
            and a["exposure"]=="UNKNOWN" for a in out["assessments"]))
        self.assertFalse(out["canonical_ingestion_qualified"])
        self.assertFalse(out["action_authorized"])
        self.assertEqual(out,review_legacy(list(reversed(rows)),g,through_tick=4))
        aggregate=measure([("PART-0000",g,rows)],through_tick=4,allow_legacy_unsupported=True)
        self.assertEqual(aggregate["unsupported_observations"],6)
        self.assertEqual(aggregate["legacy_review"]["counts"]["UNCORROBORATED_MODELED_ALERT"],6)
        self.assertEqual(aggregate["totals"]["unique"],0)
        changed=rows+[dict(rows[0],value=0),rows[1]]
        conflict=review_legacy(changed,g,through_tick=4)
        self.assertEqual(conflict["counts"]["CONFLICTING_SAMPLES"],1)
        self.assertEqual(conflict["occurrences"]-conflict["unique"],1)
        self.assertEqual(review_legacy(rows,g,through_tick=5)["counts"]["NO_CURRENT_SAMPLE"],6)
        for mutation in (dict(rows[0],production_authorized=True),dict(rows[0],unit="bad"),
                         dict(rows[0],tick=5),dict(rows[0],value=-1)):
            with self.assertRaises(ValueError):review_legacy([mutation],g,through_tick=4)
    def test_legacy_public_contract_independent_of_private_catalog(self):
        from unittest.mock import patch
        from enterprise_legacy_observation_review import PAIRS,review_legacy
        expected={
            ("NODE-CI-ENT-ASSET-LYO","http_error_rate"):"application",
            ("NODE-CI-ROOT","request_timeout_rate"):"application",
            ("NODE-CI-ROOT","http_error_rate"):"application",
            ("NODE-CI-ENT-PC-FIN-01","device_error_count"):"endpoint",
            ("NODE-CI-ENT-PC-SALES-01","device_error_count"):"endpoint",
            ("NODE-CI-ENT-PC-HR-01","device_error_count"):"endpoint",
        }
        self.assertEqual(PAIRS,expected)
        g=graph()
        row={"resource":"NODE-CI-ENT-PC-FIN-01","metric":"device_error_count",
             "unit":"count","tick":4,"occurred_at":"2026-01-01T09:04:00Z",
             "value":12,"classification":"MODEL_GENERATED_OBSERVATION",
             "production_authorized":False}
        with patch("enterprise_scenarios.CATALOG",()):
            self.assertEqual(review_legacy([row],g,through_tick=4)["occurrences"],1)
            result=measure([("PART-0000",g,[row])],through_tick=4,allow_legacy_unsupported=True)
            self.assertEqual(result["unsupported_observations"],1)
            self.assertFalse(result["action_authorized"])
            with self.assertRaises(ValueError):
                measure([("PART-0000",g,[dict(row,metric="unknown_metric")])],
                        through_tick=4,allow_legacy_unsupported=True)
    def test_legacy_topology_references_without_subject_claim(self):
        from enterprise_context import Graph,digest
        from enterprise_legacy_observation_review import review_legacy,topology_reference
        g=graph()
        root="NODE-CI-ROOT"
        endpoint="NODE-CI-ENT-PC-FIN-01"
        pay="NODE-CI-ENT-APP-PAY"
        crm="NODE-CI-ENT-APP-CRM"
        user="NODE-CI-ENT-USER-FIN-01"
        ref=topology_reference(g,root,"application")
        self.assertEqual(ref["associated_application_ids"],sorted([pay,crm]))
        self.assertEqual(ref["associated_user_ids"],[])
        device=topology_reference(g,endpoint,"endpoint")
        self.assertEqual(device["associated_user_ids"],[user])
        self.assertIn(pay,device["associated_application_ids"])
        self.assertNotIn(crm,device["associated_application_ids"])
        self.assertIn({"source_id":user,"target_id":endpoint,"relation_type":"uses_device"},device["relations"])
        for item in (ref,device):
            self.assertEqual(item["reference_sha256"],digest({k:v for k,v in item.items() if k!="reference_sha256"}))
            self.assertEqual(item["subject_binding"],"UNAVAILABLE")
            self.assertFalse(item["observed_outage_established"])
            self.assertFalse(item["action_authorized"])
        row={"resource":root,"metric":"http_error_rate","unit":"percent","tick":4,
             "occurred_at":"2026-01-01T09:04:00Z","value":12,
             "classification":"MODEL_GENERATED_OBSERVATION","production_authorized":False}
        projection=review_legacy([row],g,through_tick=4)
        self.assertEqual(len(projection["assessments"]),6)
        self.assertEqual(projection["counts"]["NO_CURRENT_SAMPLE"],5)
        matches=[a for a in projection["assessments"]
                 if (a["resource"],a["metric"])==(root,"http_error_rate")]
        self.assertEqual(len(matches),1)
        reviewed=matches[0]
        self.assertEqual(reviewed["sample_status"],"CURRENT")
        self.assertEqual(reviewed["sample_values"],[12])
        self.assertEqual(reviewed["disposition"],"UNCORROBORATED_MODELED_ALERT")
        self.assertTrue(all(a["sample_status"]=="ABSENT_IN_WINDOW" and
                            a["sample_values"]==[] and a["latest_tick"] is None
                            for a in projection["assessments"] if a is not reviewed))
        self.assertEqual(reviewed["topology_reference"],ref)
        self.assertIsNone(reviewed["application_id"])
        self.assertIsNone(reviewed["user_id"])
        raw={"nodes":list(g.nodes.values()),"edges":[{"source_id":a,"target_id":b,"relation_type":rel}
            for a,b,rel in g.edges if (a,b,rel)!=(crm,root,"depends_on")]}
        changed=topology_reference(Graph(raw),root,"application")
        self.assertEqual(changed["associated_application_ids"],[pay])
        self.assertNotEqual(changed["reference_sha256"],ref["reference_sha256"])
        with self.assertRaises(ValueError):topology_reference(g,endpoint,"application")
if __name__=="__main__":unittest.main()
