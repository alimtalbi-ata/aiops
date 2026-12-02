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
if __name__=="__main__":unittest.main()
