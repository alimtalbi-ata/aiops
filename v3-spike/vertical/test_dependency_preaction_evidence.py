import unittest
from copy import deepcopy
from unittest.mock import patch
from dependency_preaction import PreactionOwner, MAX_AGE_NS
from dependency_preaction_evidence import owner_rows, observation_rows, readback, read_observation
from dependency_component_archive import digest
from lab_service_dependency_fixtures import DependencyFixture, KINDS, campaign
from ingestion_demo import ingest
from recovery_verify import verify_component_archive
from test_dependency_verify_readback import RID, STAMP

def context(rows):
    incident = ingest(rows)["incidents"][0]
    signals = incident["evidence"]
    verified = [{"evidence_id": "EVD-" + format(i+1, "016X"), "payload_hash": digest(sig), "signal": sig}
                for i, sig in enumerate(signals)]
    refs = [{k: r[k] for k in ("evidence_id", "payload_hash")} for r in verified]
    return ({"run": {"run_id": RID, "incident_id": "INC-CI-INGEST-"+"a"*32, "mode": "DEMO"},
             "production_authorized": False},
            {"run_id": RID, "classification": "SYNTHETIC_LAB_CONTEXT", "policy": "DENY",
             "root": incident["resource"], "production_authorized": False,
             "evidence": refs, "verified_signals": verified})

class EvidenceBindingTests(unittest.TestCase):
    def test_roundtrip_both_live_families(self):
        for kind in KINDS:
            with self.subTest(kind=kind), DependencyFixture(kind) as target:
                owner = PreactionOwner(target)
                target.inject()
                receipt = owner.observe()
                rows = owner_rows(owner, receipt, STAMP)
                self.assertEqual(len(rows), 2)
                self.assertEqual(ingest(rows)["incidents"], ingest(rows[::-1]+[rows[0]])["incidents"])
                c = context(rows)
                proof = readback(lambda _: deepcopy(c), RID)
                self.assertEqual(proof["receipt"], receipt)
                self.assertEqual(proof["evidence"], c[1]["evidence"])
                for key in ("live_freshness_attested", "action_authorized", "worker_action_verified",
                            "learn_eligible", "production_authorized"):
                    self.assertIs(proof[key], False)
                self.assertEqual(proof["operational_decision"], "DENY")
                self.assertEqual(target.attempts, 0)
                with self.assertRaises(ValueError):
                    verify_component_archive(lambda _: deepcopy(c), RID)

    def test_owner_expiry_and_history_distinction(self):
        with DependencyFixture("CACHE_CONNECTION_FAILURE") as target:
            owner = PreactionOwner(target)
            target.inject()
            receipt = owner.observe()
            rows = owner_rows(owner, receipt, STAMP)
            with patch("dependency_preaction.time.monotonic_ns", return_value=owner._fault_ns+MAX_AGE_NS+1):
                with self.assertRaises(ValueError):
                    owner_rows(owner, receipt, STAMP)
            target.restore(target_id=target.target_id)
            with self.assertRaises(ValueError):
                owner_rows(owner, receipt, STAMP)
            proof = readback(lambda _: context(rows), RID)
            self.assertFalse(proof["live_freshness_attested"])
            self.assertFalse(proof["action_authorized"])

    def test_foreign_receipts_and_archive_rejection(self):
        with DependencyFixture("CACHE_CONNECTION_FAILURE") as a, DependencyFixture("BROKER_CONSUMER_FAILURE") as b:
            oa, ob = PreactionOwner(a), PreactionOwner(b)
            a.inject(); b.inject()
            ra, rb = oa.observe(), ob.observe()
            with self.assertRaises(ValueError):
                owner_rows(oa, rb, STAMP)
            altered = deepcopy(ra)
            altered["observation"]["target_id"] = "0"*32
            altered["observation_sha256"] = digest(altered["observation"])
            with self.assertRaises(ValueError):
                owner_rows(oa, altered, STAMP)
            with self.assertRaises(ValueError):
                observation_rows(campaign(a.kind), STAMP)

    def test_invalid_signal_and_context(self):
        with DependencyFixture("CACHE_CONNECTION_FAILURE") as target:
            owner = PreactionOwner(target); target.inject()
            rows = owner_rows(owner, owner.observe(), STAMP)
            c = context(rows)
            for mutate in (
                lambda x: x[0]["run"].update(mode="LIVE"),
                lambda x: x[1].update(policy="ALLOW"),
                lambda x: x[1]["evidence"][0].update(payload_hash="0"*64),
                lambda x: x[1]["verified_signals"][0]["signal"].update(sha256="0"*64),
                lambda x: x[1]["verified_signals"][0]["signal"].update(source="event:lab-dependency-archive"),
                lambda x: x[1]["verified_signals"][0]["signal"]["enterprise"].update(message="{}"),
                lambda x: x[1]["verified_signals"].pop(),
            ):
                changed = deepcopy(c); mutate(changed)
                with self.assertRaises(ValueError):
                    readback(lambda _: deepcopy(changed), RID)
            reads = iter((c, deepcopy(c)))
            other = deepcopy(c); other[0]["run"]["status"] = "CHANGED"
            reads = iter((c, other))
            with self.assertRaises(ValueError):
                readback(lambda _: next(reads), RID)

if __name__ == "__main__":
    unittest.main()
