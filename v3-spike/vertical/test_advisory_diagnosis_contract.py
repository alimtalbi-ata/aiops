"""Regression tests for the existing read-only adapter contract."""
import unittest
from incident_adapter_contract import (
    ADVICE_CLASSIFICATION, SCHEMA, INCIDENT_TYPES, UNKNOWN_INCIDENT,
    KNOWN_LAB_CANDIDATES, ContractError, EvidenceRef, Observation,
    validate_advice, candidate_for_policy, _digest,
)


class AdvisoryDiagnosisTests(unittest.TestCase):
    def observation(self, kind, digest="a" * 64):
        return Observation("tenant", "asset", "run", "incident", kind,
                           "2026-12-01T00:00:00Z", "2026-12-01T00:00:01Z",
                           (EvidenceRef("ev", "b" * 64, "2026-12-01T00:00:00Z"),), digest)

    def raw(self, obs, **changes):
        data = dict(schema=SCHEMA, classification=ADVICE_CLASSIFICATION,
                    observation_sha256=obs.observation_sha256, state="DIAGNOSIS_ONLY",
                    hypothesis="Measured degradation", resolution_candidate=None,
                    evidence_refs=["ev"], production_authorized=False,
                    action_authorized=False, operational_decision="DENY")
        data.update(changes)
        return dict(data, advice_sha256=_digest(data))

    def test_registered_types_without_action(self):
        kinds = INCIDENT_TYPES - set(KNOWN_LAB_CANDIDATES) - {UNKNOWN_INCIDENT}
        self.assertGreaterEqual(len(kinds), 3)
        for kind in sorted(kinds):
            with self.subTest(kind=kind):
                obs = self.observation(kind)
                advice = validate_advice(self.raw(obs), obs)
                handoff = candidate_for_policy(obs, advice)
                self.assertIsNone(handoff["worker_submission"])
                self.assertIsNone(handoff["resolution_candidate"])
                self.assertFalse(handoff["action_authorized"])
                self.assertFalse(handoff["production_authorized"])
                self.assertEqual(handoff["operational_decision"], "DENY")

    def test_unknown_abstains(self):
        obs = self.observation(UNKNOWN_INCIDENT)
        with self.assertRaises(ContractError):
            validate_advice(self.raw(obs), obs)
        self.assertEqual(validate_advice(self.raw(obs, state="UNKNOWN", hypothesis=None), obs).state, "UNKNOWN")

    def test_diagnosis_cannot_propose_action(self):
        obs = self.observation("DNS_SERVFAIL")
        with self.assertRaises(ContractError):
            validate_advice(self.raw(obs, resolution_candidate="RESET_LAB_DNS_FIXTURE"), obs)
        with self.assertRaises(ContractError):
            validate_advice(self.raw(obs, state="CANDIDATE_ONLY", resolution_candidate="UNREGISTERED"), obs)
        with self.assertRaises(ContractError):
            validate_advice(self.raw(obs, state="CANDIDATE_ONLY", resolution_candidate=[]), obs)
        advice = validate_advice(self.raw(obs, state="CANDIDATE_ONLY", resolution_candidate="RESET_LAB_DNS_FIXTURE"), obs)
        self.assertFalse(candidate_for_policy(obs, advice)["action_authorized"])

    def test_scope_and_authority(self):
        obs = self.observation("DNS_SERVFAIL")
        for changes in (dict(observation_sha256="c"*64), dict(evidence_refs=["other"]),
                        dict(action_authorized=True), dict(production_authorized=True)):
            with self.subTest(changes=changes), self.assertRaises(ContractError):
                validate_advice(self.raw(obs, **changes), obs)


if __name__ == "__main__":
    unittest.main()
