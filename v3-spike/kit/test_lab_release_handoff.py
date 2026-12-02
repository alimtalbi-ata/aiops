import json
from pathlib import Path
import tempfile
import unittest
import zipfile
from lab_release_handoff import BASE_SERVICES,LAB_TARGETS,FILES,handoff
from lab_product_gap_audit import digest
SHA="a"*40
BOM="sha256:"+"b"*64
def fixture():
    gap={"classification":"V3_LAB_PRODUCT_GAP_AUDIT","result":"HOLD_PRODUCT","lab_receipt_consistency":"PASS",
        "production_authorized":False,"product_registry_provenance":"NOT_ESTABLISHED","source_sha":SHA,
        "bom_sha256":BOM,"lab_images":{k:{} for k in BASE_SERVICES|LAB_TARGETS}}
    base={"source_sha":SHA,"production_authorized":False}
    cold={**base,"classification":"V3_E17_NO_CHECKOUT_RUNTIME","bom_sha256":BOM,"result":"PASS","checkout_present":False,
        "product_build":False,"atomic_multistore_recovery":False,"application_pg_restore":"PASS",
        "business_policy_audit_restore":"PASS","temporal_history_restore":"PASS","verified_change_restore":"PASS",
        "hitl_restore":"PASS_ISOLATED_SQLITE","archive_sha256":"a","sbom_index_sha256":"b"}
    campaign={**base,"classification":"V3_OCI_CAPACITY_BOUNDED_CAMPAIGN","bom_sha256":BOM,"result":"PASS",
        "l4_ready":False,"product_build":False,"checkout_required":False,"model_artifacts_fetched_separately":True,
        "services_preserved":9,"recovered":3,"learned":3,"negative_escalated":3,"recurrences":3}
    status={**base,"classification":"V3_LAB_RELEASE_STATUS","ci_run_id":"42","bom_sha256":BOM,
        "archive_sha256":"a","sbom_index_sha256":"b","hitl_topology":"EMBEDDED_IN_GAMMA","lab_installation":"PASS",
        "capacity_autonomy_from_oci":"PASS_BOUNDED_LAB","product_bom":"NOT_QUALIFIED","vulnerability_scan":"NOT_RUN"}
    replay={**base,"classification":"V3_CAPACITY_POST_RESTART_READBACK","result":"PASS","recovered":3,"learned":3,
        "negative_escalated":3,"inference_performed":False,"workflow_submissions":0}
    return gap,[cold,status,campaign,replay]
def encoded(rows):
    return [json.dumps(row,sort_keys=True).encode() for row in rows]
class HandoffTests(unittest.TestCase):
    def execute(self,gap,rows,*,bind=True,run="42"):
        if bind:
            raw=encoded(rows)
            rows[1]["cold_receipt_sha256"]=digest(raw[0]).removeprefix("sha256:")
            rows[1]["capacity_campaign_sha256"]=digest(raw[2]).removeprefix("sha256:")
        with tempfile.TemporaryDirectory() as root:
            p=Path(root)/"cold.zip"
            with zipfile.ZipFile(p,"w") as z:
                for n,b in zip(FILES,encoded(rows)):z.writestr(n,b)
            return handoff(gap,p,run)
    def test_valid_bounded_handoff(self):
        gap,rows=fixture();v=self.execute(gap,rows)
        self.assertEqual(v["result"],"HOLD_PRODUCT")
        self.assertEqual(v["logical_capabilities"]["hitl"]["owner"],"gamma")
        self.assertEqual(v["proposed_runtime_services"],sorted(BASE_SERVICES))
        self.assertEqual(v["new_required_dependency_candidates"],["postgres","temporal-postgres","twin"])
        self.assertFalse(v["production_authorized"])
    def test_reject_cross_candidate(self):
        gap,rows=fixture();rows[2]["source_sha"]="f"*40
        with self.assertRaises(ValueError):self.execute(gap,rows)
    def test_reject_unbound_campaign(self):
        gap,rows=fixture();rows[1]["capacity_campaign_sha256"]="f"*64;rows[1]["cold_receipt_sha256"]="a"*64
        with self.assertRaises(ValueError):self.execute(gap,rows,bind=False)
    def test_reject_scope_changes(self):
        for i,k,v in ((0,"atomic_multistore_recovery",True),(1,"hitl_topology","STANDALONE"),(1,"product_bom","PASS"),
                     (2,"recovered",2),(3,"workflow_submissions",1),(3,"inference_performed",True)):
            with self.subTest(key=k):
                gap,rows=fixture();rows[i][k]=v
                with self.assertRaises(ValueError):self.execute(gap,rows)
    def test_wrong_run(self):
        gap,rows=fixture()
        with self.assertRaises(ValueError):self.execute(gap,rows,run="43")
if __name__=="__main__":unittest.main()
