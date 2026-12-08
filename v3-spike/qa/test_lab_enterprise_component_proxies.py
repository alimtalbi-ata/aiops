"""Measured local proxy qualification; no vendor or Worker claims."""
from datetime import datetime, timezone
from pathlib import Path
import copy
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "vertical"))
from lab_enterprise_component_proxies import EnterpriseProxy, KINDS, campaign, count, digest
from incident_adapter_contract import ContractError, validate_observation, validate_advice, candidate_for_policy


class EnterpriseMeasuredProxyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = [campaign(k, recover=recover) for k in KINDS for recover in (True, False)]

    def test_six_measured_episodes(self):
        self.assertEqual(len({c["target_id"] for c in self.cases}), 6)
        self.assertEqual(len({c["observation"]["run_id"] for c in self.cases}), 6)
        self.assertEqual({c["domain"] for c in self.cases}, {"network", "virtualization", "storage"})
        for c in self.cases:
            with self.subTest(kind=c["incident_type"], recovery=c["fixture_restoration"]):
                self.assertEqual(count(c["baseline"], "SUCCESS"), 5)
                self.assertEqual(count(c["fault"], "UNAVAILABLE"), 0)
                recovered = c["fixture_restoration"] == 1
                self.assertEqual(count(c["after"], "SUCCESS" if recovered else "UNAVAILABLE"), 5 if recovered else 0)
                self.assertEqual(c["component_verdict"], "RECOVERED" if recovered else "NOT_RECOVERED")
                self.assertEqual(c["classification"], KINDS[c["incident_type"]])

    def test_evidence_and_policy_binding(self):
        for c in self.cases:
            raw = c["observation"]
            self.assertEqual({e["sha256"] for e in raw["evidence"]},
                             {digest(c["baseline"]), digest(c["fault"])})
            scope = {k: raw[k] for k in ("tenant_id", "asset_id", "run_id")}
            obs = validate_observation(raw, **scope, now=datetime.now(timezone.utc))
            handoff = candidate_for_policy(obs, validate_advice(c["advice"], obs))
            self.assertEqual(handoff, c["handoff"])
            self.assertEqual(handoff["operational_decision"], "DENY")
            self.assertIsNone(handoff["resolution_candidate"])
            self.assertIsNone(handoff["worker_submission"])
            for key in ("vendor_connection", "ai_inference", "learn_eligible", "production_authorized", "action_authorized"):
                self.assertIs(c[key], False)
            self.assertEqual(c["worker_executions"], 0)
            self.assertEqual(c["policy_admissions"], 0)
            self.assertEqual(c["root_cause"], "UNKNOWN")

    def test_cross_run_and_tenant_rejected_even_rehashed(self):
        for c in self.cases:
            scope = {k: c["observation"][k] for k in ("tenant_id", "asset_id", "run_id")}
            for key in ("tenant_id", "asset_id", "run_id"):
                raw = copy.deepcopy(c["observation"])
                raw["evidence"][0][key] = "FOREIGN"
                del raw["observation_sha256"]
                raw["observation_sha256"] = digest(raw)
                with self.assertRaises(ContractError):
                    validate_observation(raw, **scope, now=datetime.now(timezone.utc))

    def test_no_candidate_for_new_types(self):
        for c in self.cases:
            raw = c["observation"]
            scope = {k: raw[k] for k in ("tenant_id", "asset_id", "run_id")}
            obs = validate_observation(raw, **scope, now=datetime.now(timezone.utc))
            advice = copy.deepcopy(c["advice"])
            advice["state"] = "CANDIDATE_ONLY"
            advice["resolution_candidate"] = "RESET_LAB_DNS_FIXTURE"
            del advice["advice_sha256"]
            advice["advice_sha256"] = digest(advice)
            with self.assertRaises(ContractError):
                validate_advice(advice, obs)

    def test_wrong_owner_and_replay_rejected(self):
        for kind in KINDS:
            with EnterpriseProxy(kind) as proxy:
                with self.assertRaises(ValueError):
                    proxy.restore(target_id=proxy.target_id)
                proxy.inject()
                with self.assertRaises(ValueError):
                    proxy.restore(target_id="FOREIGN")
                proxy.restore(target_id=proxy.target_id)
                with self.assertRaises(ValueError):
                    proxy.restore(target_id=proxy.target_id)
            with self.assertRaises(ValueError):
                proxy.probe()

    def test_invalid_inputs(self):
        with self.assertRaises(ValueError):
            EnterpriseProxy("UNKNOWN")
        with self.assertRaises(ValueError):
            campaign("NETWORK_PACKET_LOSS", recover=1)
        altered = copy.deepcopy(self.cases[0]["baseline"])
        altered["samples"][0]["elapsed_ns"] = True
        with self.assertRaises(ValueError):
            count(altered)


if __name__ == "__main__":
    unittest.main()
