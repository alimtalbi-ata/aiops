"""Existing Policy validation exercised through the after-join proof boundary."""
import unittest

from dependency_cache_canonical_readback import canonical_after_join
from dependency_component_archive import digest
from policy.test_e32_cache_admission import fixture

SHA = "e" * 40


def joined_fixture(prepared, verdict="RECOVERED"):
    return dict(classification="E32_CACHE_RECIPE_RECEIPTS_JOINED_ONLY",source_sha=SHA,
                **{k:prepared[k] for k in ("run_id","incident_id","review_id","target_id")},
                resource="NODE-CI-ENT-CACHE-PAY",admission_id="LAB-"+"e"*32,
                plan_sha256=digest(prepared),action_sha256="a"*64,policy_readback_sha256="b"*64,
                temporal_history_sha256="c"*64,verify_record_sha256="d"*64,
                component_verdict=verdict,production_authorized=False,learn_eligible=False,
                canonical_evidence_qualified=False,signed_installation_qualified=False)


class CanonicalReadbackTests(unittest.TestCase):
    def setUp(self):
        packet,self.core,self.rows=fixture()
        self.plan=packet["prepared"]
        self.review=packet["snapshot"]["record"]
        self.joined=joined_fixture(self.plan)
        self.calls=[]
        self.change=False

    def read_run(self,rid):
        self.calls.append(("core",rid))
        result=dict(self.core)
        if self.change and len(self.calls)==3:
            result["status"]="CHANGED"
        return {"run":result}

    def read_evidence(self,rid):
        self.calls.append(("evidence",rid))
        return {"items":self.rows}

    def run_readback(self):
        return canonical_after_join(self.joined,self.review,self.plan,SHA,
                                    self.read_run,self.read_evidence)

    def test_exact_three_original_signals_no_payload_or_new_decision(self):
        out=self.run_readback()
        self.assertEqual(self.calls,[(s,self.plan["run_id"]) for s in ("core","evidence","core")])
        self.assertEqual(out["classification"],"E32_CACHE_ORIGINAL_SIGNALS_READBACK_ONLY")
        self.assertEqual(out["original_signals"],self.review["binding"]["bindings"])
        self.assertEqual(out["joined_receipt_sha256"],digest(self.joined))
        self.assertIs(out["learn_eligible"],False)
        self.assertIs(out["post_action_evidence_created"],False)
        self.assertEqual(out["operational_decision"],"DENY")

    def test_unrecovered_preserved_without_reinterpreting_history(self):
        self.joined["component_verdict"]="NOT_RECOVERED"
        self.assertEqual(self.run_readback()["component_verdict"],"NOT_RECOVERED")

    def test_wrong_join_source_or_plan_never_reads_backend(self):
        self.joined["source_sha"]="f"*40
        with self.assertRaisesRegex(ValueError,"foreign"):
            self.run_readback()
        self.joined["source_sha"]=SHA
        self.plan["deadline_monotonic_ns"]+=1
        with self.assertRaisesRegex(ValueError,"plan"):
            self.run_readback()
        self.assertEqual(self.calls,[])

    def test_drift_between_two_core_reads_rejected(self):
        self.change=True
        with self.assertRaisesRegex(ValueError,"changed"):
            self.run_readback()

    def test_foreign_payload_rejected_even_when_reference_unchanged(self):
        self.rows[2]["payload"]["resource"]="NODE-CI-ENT-QUEUE-CRM"
        with self.assertRaisesRegex(ValueError,"corrupt"):
            self.run_readback()

    def test_foreign_evidence_alias_or_missing_record_rejected(self):
        self.rows[1]["evidence_id"]=self.rows[0]["evidence_id"]
        with self.assertRaisesRegex(ValueError,"corrupt"):
            self.run_readback()
        self.rows.pop()
        with self.assertRaisesRegex(ValueError,"incomplete"):
            self.run_readback()


if __name__=="__main__":
    unittest.main()
