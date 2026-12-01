"""Regression tests for the existing read-only adapter contract."""
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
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

    def test_simultaneous_distinct_advisory_envelopes(self):
        # Contract-level concurrency only, not a real model/runtime campaign.
        # All windows overlap; scope and evidence stay independent.
        kinds=sorted(INCIDENT_TYPES-set(KNOWN_LAB_CANDIDATES)-{UNKNOWN_INCIDENT})
        self.assertGreaterEqual(len(kinds),3)
        observations=[]
        for i,kind in enumerate(kinds+[UNKNOWN_INCIDENT]):
            obs=self.observation(kind,digest=format(i+1,'064x'))
            obs=replace(obs,asset_id='asset-'+str(i),run_id='run-'+str(i),
                        incident_id='incident-'+str(i),
                        evidence=(EvidenceRef('ev-'+str(i),format(i+100,'064x'),
                                              '2026-12-01T00:00:00Z'),))
            observations.append(obs)
        def review(obs):
            fields={'evidence_refs':[obs.evidence[0].ref_id]}
            if obs.incident_type==UNKNOWN_INCIDENT:
                fields.update(state='UNKNOWN',hypothesis=None)
            raw=self.raw(obs,**fields)
            return raw,candidate_for_policy(obs,validate_advice(raw,obs))
        with ThreadPoolExecutor(max_workers=4) as pool:
            result=list(pool.map(review,observations))
        self.assertEqual(len({h['run_id'] for _,h in result}),len(observations))
        for i,(raw,handoff) in enumerate(result):
            obs=observations[i]
            self.assertEqual(handoff['run_id'],obs.run_id)
            self.assertEqual(handoff['observation_sha256'],obs.observation_sha256)
            self.assertIsNone(handoff['worker_submission'])
            self.assertIsNone(handoff['resolution_candidate'])
            self.assertFalse(handoff['action_authorized'])
            self.assertEqual(handoff['operational_decision'],'DENY')
            with self.assertRaises(ContractError):
                validate_advice(raw,observations[(i+1)%len(observations)])

    def test_scope_and_authority(self):
        obs = self.observation("DNS_SERVFAIL")
        for changes in (dict(observation_sha256="c"*64), dict(evidence_refs=["other"]),
                        dict(action_authorized=True), dict(production_authorized=True)):
            with self.subTest(changes=changes), self.assertRaises(ContractError):
                validate_advice(self.raw(obs, **changes), obs)


if __name__ == "__main__":
    unittest.main()
