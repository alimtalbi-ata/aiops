"""Validate terminal API contract before the first real signed native receiver."""
from copy import deepcopy
import unittest

from e32_native_receiver_reconcile import terminal_readback


class TerminalReadbackTest(unittest.TestCase):
    def fixture(self, status):
        rid="RUN-"+"A"*16
        incident="INC-CI-INGEST-"+"a"*32
        verdict="RECOVERED" if status=="RESOLVED" else "NOT_RECOVERED"
        stage="PASS" if status=="RESOLVED" else "BLOCKED"
        receipt=dict(classification="E32_CORE_RECONCILIATION_RECORDED",
            source_sha="a"*40,run_id=rid,incident_id=incident,status=status,
            expected_version=1,final_version=4,temporal_run_id="11111111-2222-4444-8888-111111111111",
            component_verdict=verdict,original_evidence_ids=["EVD-"+str(i)*16 for i in range(1,4)],
            joined_receipt_sha256="b"*64,idempotent=False,
            production_authorized=False,learn_eligible=False)
        view=dict(run=dict(run_id=rid,incident_id=incident,mode="DEMO",scenario_id="CI-INGEST",
                           status=status,version=4),
                  events=[dict(event_type="E32_OUTCOME_RECONCILED",stage="RECONCILE",
                    status=stage,decision=verdict,sequence=2,evidence_ids=receipt["original_evidence_ids"],
                    payload={k:v for k,v in receipt.items() if k!="idempotent"})],
                  stages=[dict(stage="RECONCILE",state=stage)])
        return receipt,view

    def test_terminal_projection_matches_both_verdicts(self):
        for status in ("RESOLVED","BLOCKED"):
            with self.subTest(status=status):
                receipt,view=self.fixture(status)
                proof=terminal_readback(receipt,view)
                self.assertEqual(proof["status"],status)
                self.assertEqual(proof["version"],4)
                self.assertEqual(proof["original_evidence_ids"],receipt["original_evidence_ids"])

    def test_missing_duplicate_or_stale_projection_cannot_publish(self):
        receipt,view=self.fixture("RESOLVED")
        cases=[]
        for field,value in (("version",3),("status","CREATED"),("run_id","RUN-"+"B"*16)):
            x=deepcopy(view);x["run"][field]=value;cases.append(x)
        x=deepcopy(view);x["events"]=[];cases.append(x)
        x=deepcopy(view);x["events"]*=2;cases.append(x)
        x=deepcopy(view);x["events"][0]["evidence_ids"]=[];cases.append(x)
        x=deepcopy(view);x["events"][0]["payload"]["temporal_run_id"]="foreign";cases.append(x)
        x=deepcopy(view);x["stages"][0]["state"]="PENDING";cases.append(x)
        for i,x in enumerate(cases):
            with self.subTest(case=i),self.assertRaises(ValueError):
                terminal_readback(receipt,x)
