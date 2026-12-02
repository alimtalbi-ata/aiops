"""Exercise the actual ingestion and archive Verify boundary with trusted-reader fixtures."""
import unittest
from copy import deepcopy
from dependency_component_archive import ROOTS,archive_rows,digest
from lab_service_dependency_fixtures import campaign
from ingestion_demo import ingest
from recovery_verify import verify_component_archive

RID="RUN-0000000000000001"
STAMP="2026-12-02T00:00:00Z"

def context(receipt):
    root=ROOTS[receipt["incident_type"]]
    rows=archive_rows(receipt,STAMP)
    normalized=ingest(rows)
    replay=ingest(rows[::-1]+[rows[0]])
    if normalized["incidents"]!=replay["incidents"]:
        raise ValueError("non-idempotent normalized ingestion")
    signals=normalized["incidents"][0]["evidence"]
    verified=[{"evidence_id":"EVD-"+format(i+1,"016X"),"payload_hash":digest(sig),"signal":sig}
              for i,sig in enumerate(signals)]
    refs=[{k:r[k] for k in ("evidence_id","payload_hash")} for r in verified]
    return ({"run":{"run_id":RID,"incident_id":"INC-CI-INGEST-"+"a"*32,"mode":"DEMO"},"production_authorized":False},
            {"run_id":RID,"classification":"SYNTHETIC_LAB_CONTEXT","policy":"DENY",
             "root":root,"production_authorized":False,"evidence":refs,"verified_signals":verified})

class DependencyVerifyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.receipts=[campaign(k,restore=r) for k in ROOTS for r in (True,False)]
    def test_normalized_ingestion_to_verify(self):
        for receipt in self.receipts:
            c=context(receipt)
            result=verify_component_archive(lambda _:deepcopy(c),RID)
            self.assertEqual(result["receipt_sha256"],digest(receipt))
            self.assertEqual(result["incident_type"],receipt["incident_type"])
            self.assertEqual(result["component_verdict"],receipt["verdict"])
            self.assertEqual(result["measurements"],{p:receipt[p] for p in ("baseline","incident","after")})
            self.assertEqual(result["evidence"],c[1]["evidence"])
            for key in ("fresh_post_action_observation","worker_action_verified","learn_eligible","causality_established","action_authorized","production_authorized"):
                self.assertIs(result[key],False)
            self.assertEqual(result["operational_decision"],"DENY")
    def test_measured_outcome_does_not_attest_controller_causality(self):
        for receipt in self.receipts:
            changed=deepcopy(receipt)
            changed["controller_restorations"]=1-changed["controller_restorations"]
            c=context(changed)
            result=verify_component_archive(lambda _:deepcopy(c),RID)
            self.assertEqual(result["component_verdict"],receipt["verdict"])
            self.assertEqual(result["receipt_sha256"],digest(changed))
            self.assertFalse(result["causality_established"])
            self.assertFalse(result["worker_action_verified"])
            self.assertFalse(result["learn_eligible"])
            self.assertFalse(result["action_authorized"])
    def test_scope_and_reference_rejection(self):
        for receipt in self.receipts:
            for mutate in (
                lambda c:c[0]["run"].update(mode="LIVE"),
                lambda c:c[0]["run"].update(run_id="RUN-0000000000000002"),
                lambda c:c[0].update(production_authorized=True),
                lambda c:c[1].update(policy="ALLOW"),
                lambda c:c[1].update(root="NODE-CI-ENT-LINUX-PAR"),
                lambda c:c[1]["evidence"][0].update(payload_hash="0"*64),
                lambda c:c[1]["verified_signals"][0]["signal"].update(source="event:lab-component-archive"),
                lambda c:c[1]["verified_signals"].pop(),
            ):
                c=context(receipt);mutate(c)
                with self.assertRaises(ValueError):
                    verify_component_archive(lambda _:deepcopy(c),RID)
    def test_shared_reader_changes_and_outage(self):
        for receipt in self.receipts:
            for field in ("run","signal","evidence","unavailable"):
                c=context(receipt);reads=0
                def reader(_):
                    nonlocal reads
                    reads+=1
                    if reads==2:
                        if field=="unavailable":raise OSError("reader unavailable")
                        if field=="run":c[0]["run"]["status"]="CHANGED"
                        if field=="signal":c[1]["verified_signals"][0]["signal"]["enterprise"]["message"]="changed"
                        if field=="evidence":c[1]["evidence"].pop()
                    return c
                with self.assertRaises(OSError if field=="unavailable" else ValueError):
                    verify_component_archive(reader,RID)
                self.assertEqual(reads,2)

if __name__=="__main__":unittest.main()
