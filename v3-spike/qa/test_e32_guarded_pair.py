"""Synthetic Analyst/Critic, injected Core/Evidence, real SQLite guard and Policy."""
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from ai_invocation_ledger import InvocationLedger
from dependency_component_archive import digest
from dependency_guarded_publication import GuardedReviewPublisher
from dependency_policy_preflight import prepare_admission_input
from dependency_preaction import PreactionOwner
from dependency_preaction_integrated import SPECS, check_policy_pair, guard_databases
from ingestion_demo import ingest
from lab_service_dependency_fixtures import DependencyFixture, KINDS
from test_dependency_preaction_evidence import context
from test_dependency_preaction_review import A, C, fake
from test_dependency_verify_readback import RID
from test_enterprise_catalog_v2 import expanded_graph


class PairPolicyTests(unittest.TestCase):
    def episode(self, kind, mode):
        def answer(role, *args, **kwargs):
            result, inv = fake(role, *args, **kwargs)
            if mode == "unavailable" and role == "ANALYST":
                inv.update(status="UNAVAILABLE_OR_INVALID", usage_source="unavailable",
                           total_tokens=None, prompt_tokens=None, completion_tokens=None)
                return None, inv
            if (mode, role) in (("abstain", "ANALYST"), ("critic_abstain", "CRITIC")):
                result = {"candidate_id": None, "evidence_ids": [], "verdict": "ABSTAIN"}
            if mode == "challenge" and role == "CRITIC":
                result["verdict"] = "CHALLENGE_CANDIDATE"
            if mode == "invalid" and role == "CRITIC":
                result["evidence_ids"] = ["UNBOUND"]
            return result, inv

        saved = {}
        def publish(rows):
            core, ctx = context(rows)
            core["run"]["incident_id"] = "INC-CI-INGEST-" + digest(ingest(rows)["incidents"][0])[:32]
            saved[RID] = core, ctx
            return RID

        def read(rid):
            return deepcopy(saved[rid])

        with tempfile.TemporaryDirectory() as root, DependencyFixture(kind) as target:
            owner = PreactionOwner(target)
            target.inject()
            receipt = owner.observe()
            ledger = InvocationLedger(root)
            with guard_databases(Path(root), "a"*40, 1, kind, target.target_id, "b"*64,
                                 create=True) as (authority, witness, scope, key):
                guard = GuardedReviewPublisher(authority, witness, scope, key, 0, expanded_graph())
                providers = [dict(p, model=spec[0]) for p, spec in zip((A, C), SPECS)]
                with patch("dependency_preaction_review.call", side_effect=answer) as calls:
                    record = ledger.execute_preaction(owner, receipt, publish, read, *providers,
                                                      publication_guard=guard)
                self.assertEqual(calls.call_count, 1 if mode in ("abstain", "unavailable") else 2)
                rid = record["review_id"]
                self.assertEqual(ledger.read_preaction(rid, read, RID), record)
                case = {}
                args = (case, record, ledger, owner, receipt, read, guard)
                if mode in ("invalid", "abstain", "unavailable"):
                    with self.assertRaisesRegex(ValueError, "incomplete validated model pair"):
                        check_policy_pair(*args)
                    detail = case["incomplete_pair"]
                    self.assertEqual(detail["abstained_roles"], ["ANALYST"] if mode == "abstain" else [])
                    if mode == "invalid":
                        self.assertEqual(detail["invocations"][-1]["status"], "REJECTED")
                        self.assertNotIn("UNBOUND", str(detail))
                else:
                    check_policy_pair(*args)
                    self.assertNotIn("incomplete_pair", case)
                decision = case["policy_preflight"]
                self.assertEqual(decision["decision"], "PREFLIGHT_PASSED" if mode == "agree" else "ESCALATE")
                self.assertEqual(decision["operational_decision"], "DENY")
                self.assertEqual(decision["max_attempts"], 0)
                self.assertIs(decision["production_authorized"], False)
                self.assertIs(decision["action_authorized"], False)
                if mode != "agree":
                    self.assertEqual(decision["reason"], "ADVISORY_NOT_SUPPORTED")
                    with self.assertRaises(ValueError):
                        prepare_admission_input(ledger, owner, receipt, rid, RID, read,
                                                publication_guard=guard, enabled=True)
                self.assertEqual(target.attempts, 0)

    def test_guarded_policy(self):
        for kind in KINDS:
            for mode in ("abstain", "invalid", "challenge", "agree", "critic_abstain", "unavailable"):
                with self.subTest(kind=kind, mode=mode):
                    self.episode(kind, mode)
