"""Pure unit tests; no runtime, network, execution or real LAB coverage implied."""
import copy
from dataclasses import replace
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "vertical"))
from incident_adapter_contract import (  # noqa: E402
    ADVICE_CLASSIFICATION, LAB_CLASSIFICATION, SCHEMA, ContractError,
    candidate_for_policy, validate_advice, validate_observation, UNKNOWN_INCIDENT,
)
from enterprise_incident_portfolio import list_enterprise_incidents

NOW = datetime(2026, 11, 29, 20, 0, 30, tzinfo=timezone.utc)


def stamp(data, field):
    data[field] = hashlib.sha256(json.dumps(
        {k: v for k, v in data.items() if k != field},
        sort_keys=True, separators=(",", ":"), ensure_ascii=True,
        allow_nan=False).encode("ascii")).hexdigest()
    return data


def observed(incident_type="DNS_SERVFAIL"):
    return stamp({
        "schema": SCHEMA, "classification": LAB_CLASSIFICATION,
        "tenant_id": "TENANT-LAB", "asset_id": "ASSET-DNS", "run_id": "RUN-1234",
        "incident_id": "INC-1234", "incident_type": incident_type,
        "mode": "DEMO", "window_start": "2026-11-29T19:59:00Z",
        "window_end": "2026-11-29T20:00:00Z",
        "evidence": [{"ref_id": "EV-1", "sha256": "a" * 64,
                      "observed_at": "2026-11-29T19:59:50Z",
                      "tenant_id": "TENANT-LAB", "asset_id": "ASSET-DNS",
                      "run_id": "RUN-1234"}],
        "production_authorized": False, "action_authorized": False,
        "operational_decision": "DENY"
    }, "observation_sha256")


def advisory(obs, state="CANDIDATE_ONLY"):
    return stamp({
        "schema": SCHEMA, "classification": ADVICE_CLASSIFICATION,
        "observation_sha256": obs.observation_sha256, "state": state,
        "hypothesis": "DNS_SERVFAIL" if state == "CANDIDATE_ONLY" else None,
        "resolution_candidate": "RESET_LAB_DNS_FIXTURE" if state == "CANDIDATE_ONLY" else None,
        "evidence_refs": ["EV-1"], "production_authorized": False,
        "action_authorized": False, "operational_decision": "DENY"
    }, "advice_sha256")


class AdapterContractTests(unittest.TestCase):
    def check(self, data):
        return validate_observation(data, tenant_id="TENANT-LAB", asset_id="ASSET-DNS",
                                    run_id="RUN-1234", now=NOW)

    def rejects(self, data):
        with self.assertRaises(ContractError):
            self.check(data)

    def test_dns_advisory_is_never_worker_authorization(self):
        obs = self.check(observed())
        advice = validate_advice(advisory(obs), obs)
        handoff = candidate_for_policy(obs, advice)
        self.assertEqual(handoff["resolution_candidate"], "RESET_LAB_DNS_FIXTURE")
        self.assertIs(handoff["action_authorized"], False)
        self.assertEqual(handoff["operational_decision"], "DENY")
        self.assertIsNone(handoff["worker_submission"])

    def test_unknown_and_disputed_abstain(self):
        obs = self.check(observed())
        for state in ("UNKNOWN", "DISPUTED"):
            with self.subTest(state=state):
                handoff = candidate_for_policy(obs, validate_advice(advisory(obs, state), obs))
                self.assertIsNone(handoff["resolution_candidate"])

    def test_multidomain_catalog_observations_and_abstention(self):
        rows = list_enterprise_incidents()
        self.assertGreaterEqual(len({r["domain"] for r in rows}), 10)
        for row in rows:
            with self.subTest(incident_type=row["incident_type"]):
                obs = self.check(observed(row["incident_type"]))
                self.assertEqual(obs.incident_type, row["incident_type"])
                for state in ("UNKNOWN", "DISPUTED"):
                    handoff = candidate_for_policy(obs, validate_advice(advisory(obs, state), obs))
                    self.assertIsNone(handoff["worker_submission"])
                    self.assertIsNone(handoff["resolution_candidate"])
                    self.assertIs(handoff["action_authorized"], False)
                    self.assertIs(handoff["production_authorized"], False)
                    self.assertEqual(handoff["operational_decision"], "DENY")
                if row["incident_type"] != "DNS_SERVFAIL":
                    with self.assertRaises(ContractError):
                        validate_advice(advisory(obs), obs)

    def test_unclassified_observation_is_explicit_and_never_actionable(self):
        obs = self.check(observed(UNKNOWN_INCIDENT))
        handoff = candidate_for_policy(obs, validate_advice(advisory(obs, "UNKNOWN"), obs))
        self.assertIsNone(handoff["worker_submission"])
        self.assertIsNone(handoff["resolution_candidate"])
        with self.assertRaises(ContractError):
            validate_advice(advisory(obs), obs)
        self.rejects(observed("UNREGISTERED_VENDOR_INCIDENT"))

    def test_handoff_rejects_replaced_advice_even_for_unknown_incident(self):
        for kind in (UNKNOWN_INCIDENT, "CACHE_TIMEOUT", "CPU_SATURATION",
                     "DISK_CAPACITY", "DB_CONNECTION_SATURATION"):
            with self.subTest(kind=kind):
                obs = self.check(observed(kind))
                unknown = validate_advice(advisory(obs, "UNKNOWN"), obs)
                forged = advisory(obs)
                # A recomputed, internally consistent hash still cannot turn
                # an unclassified or unmapped incident into an action candidate.
                fake = replace(unknown, state=forged["state"],
                               hypothesis=forged["hypothesis"],
                               resolution_candidate=forged["resolution_candidate"],
                               advice_sha256=forged["advice_sha256"])
                with self.assertRaises(ContractError):
                    candidate_for_policy(obs, fake)
                with self.assertRaises(ContractError):
                    candidate_for_policy(obs, replace(unknown, resolution_candidate="RESET_LAB_DNS_FIXTURE"))
                self.assertIsNone(candidate_for_policy(obs, unknown)["resolution_candidate"])

    def test_handoff_rejects_mutated_observation_projection(self):
        obs = self.check(observed())
        advice = validate_advice(advisory(obs), obs)
        for changes in ({"tenant_id": "OTHER"}, {"asset_id": "OTHER"},
                        {"run_id": "RUN-OTHER"}, {"incident_id": "INC-OTHER"},
                        {"incident_type": UNKNOWN_INCIDENT},
                        {"evidence": (replace(obs.evidence[0], sha256="b"*64),)}):
            with self.subTest(changes=changes), self.assertRaises(ContractError):
                candidate_for_policy(replace(obs, **changes), advice)
        with self.assertRaises(ContractError):
            candidate_for_policy(obs, replace(advice, advice_sha256="0"*64))
        self.assertEqual(candidate_for_policy(obs, advice)["resolution_candidate"],
                         "RESET_LAB_DNS_FIXTURE")

    def test_handoff_rejects_rehashed_invalid_observation_all_domains(self):
        # A digest is not a signature. Construct a new, internally consistent
        # observation/advice pair without going through validate_observation.
        for row in list_enterprise_incidents():
            kind = row["incident_type"]
            for mutation in ("empty", "duplicate", "bad_hash", "outside",
                             "inverted", "unbounded", "bad_id"):
                with self.subTest(kind=kind, mutation=mutation):
                    raw = observed(kind)
                    valid = self.check(raw)
                    if mutation == "empty":
                        raw["evidence"] = []
                    elif mutation == "duplicate":
                        raw["evidence"].append(copy.deepcopy(raw["evidence"][0]))
                    elif mutation == "bad_hash":
                        raw["evidence"][0]["sha256"] = "not-a-digest"
                    elif mutation == "outside":
                        raw["evidence"][0]["observed_at"] = "2026-11-29T20:01:00Z"
                    elif mutation == "inverted":
                        raw["window_start"] = "2026-11-29T20:01:00Z"
                    elif mutation == "unbounded":
                        raw["window_start"] = "2026-11-29T19:00:00Z"
                    else:
                        raw["incident_id"] = "invalid identifier"
                    stamp(raw, "observation_sha256")
                    fake = replace(valid, incident_id=raw["incident_id"],
                        window_start=raw["window_start"], window_end=raw["window_end"],
                        evidence=tuple(replace(valid.evidence[0], ref_id=e["ref_id"],
                            sha256=e["sha256"], observed_at=e["observed_at"])
                            for e in raw["evidence"]),
                        observation_sha256=raw["observation_sha256"])
                    proposal = advisory(fake, "UNKNOWN")
                    proposal["evidence_refs"] = sorted(e.ref_id for e in fake.evidence)
                    advice = validate_advice(stamp(proposal, "advice_sha256"), fake)
                    with self.assertRaises(ContractError):
                        candidate_for_policy(fake, advice)

    def test_denies_production_even_when_digest_is_valid(self):
        data = observed()
        data["production_authorized"] = True
        self.rejects(stamp(data, "observation_sha256"))

    def test_denies_action_authorization_even_when_digest_is_valid(self):
        data = observed()
        data["action_authorized"] = True
        self.rejects(stamp(data, "observation_sha256"))

    def test_rejects_cross_tenant_evidence(self):
        data = observed()
        data["evidence"][0]["tenant_id"] = "OTHER-TENANT"
        self.rejects(stamp(data, "observation_sha256"))

    def test_rejects_wrong_expected_asset_or_run(self):
        data = observed()
        for field in ("asset_id", "run_id", "tenant_id"):
            with self.subTest(field=field):
                wrong = copy.deepcopy(data)
                wrong[field] = "OTHER"
                self.rejects(stamp(wrong, "observation_sha256"))

    def test_rejects_stale_or_future_evidence(self):
        old = observed()
        old["window_end"] = "2026-11-29T19:40:00Z"
        old["window_start"] = "2026-11-29T19:39:00Z"
        old["evidence"][0]["observed_at"] = "2026-11-29T19:39:50Z"
        self.rejects(stamp(old, "observation_sha256"))
        future = observed()
        future["window_end"] = "2026-11-29T20:10:00Z"
        future["evidence"][0]["observed_at"] = "2026-11-29T20:00:00Z"
        self.rejects(stamp(future, "observation_sha256"))

    def test_rejects_tamper_without_rehash(self):
        data = observed()
        data["incident_id"] = "INC-MODIFIED"
        self.rejects(data)

    def test_rejects_duplicate_refs(self):
        data = observed()
        data["evidence"].append(copy.deepcopy(data["evidence"][0]))
        self.rejects(stamp(data, "observation_sha256"))

    def test_rejects_unknown_action_even_with_matching_digest(self):
        obs = self.check(observed())
        data = advisory(obs)
        data["resolution_candidate"] = "RUN_SHELL"
        with self.assertRaises(ContractError):
            validate_advice(stamp(data, "advice_sha256"), obs)

    def test_rejects_stale_advice(self):
        obs = self.check(observed())
        data = advisory(obs)
        data["observation_sha256"] = "0" * 64
        with self.assertRaises(ContractError):
            validate_advice(stamp(data, "advice_sha256"), obs)

    def test_rejects_action_in_abstention(self):
        obs = self.check(observed())
        data = advisory(obs, "UNKNOWN")
        data["resolution_candidate"] = "RESET_LAB_DNS_FIXTURE"
        with self.assertRaises(ContractError):
            validate_advice(stamp(data, "advice_sha256"), obs)

    def test_rejects_cache_candidate_without_runtime_mapping(self):
        obs = self.check(observed("CACHE_TIMEOUT"))
        data = advisory(obs)
        with self.assertRaises(ContractError):
            validate_advice(data, obs)

    def test_rejects_boolean_age_limit(self):
        with self.assertRaises(ContractError):
            validate_observation(observed(), tenant_id="TENANT-LAB", asset_id="ASSET-DNS",
                                 run_id="RUN-1234", now=NOW, max_age_seconds=True)

    def test_rejects_new_unreviewed_fields(self):
        data = observed()
        data["shell_command"] = "rm -rf /"
        self.rejects(stamp(data, "observation_sha256"))

    def test_policy_revalidates_directly_constructed_advice(self):
        from dataclasses import replace
        obs = self.check(observed())
        valid = validate_advice(advisory(obs), obs)
        for changes in ({"state": "UNKNOWN"}, {"state": "INVALID"},
                        {"hypothesis": "changed"}, {"resolution_candidate": "UNREGISTERED"},
                        {"advice_sha256": "0" * 64}):
            with self.subTest(changes=changes), self.assertRaises(ContractError):
                candidate_for_policy(obs, replace(valid, **changes))

    def test_policy_rejects_cross_run_advice_across_domains(self):
        rows = list_enterprise_incidents()
        selected = {}
        for row in rows:
            selected.setdefault(row["domain"], row["incident_type"])
        observations = []
        for i, incident_type in enumerate(list(selected.values())[:3] + [UNKNOWN_INCIDENT]):
            raw = observed(incident_type)
            raw["run_id"] = raw["evidence"][0]["run_id"] = f"RUN-{i}"
            raw["asset_id"] = raw["evidence"][0]["asset_id"] = f"ASSET-{i}"
            raw["incident_id"] = f"INC-{i}"
            obs = validate_observation(stamp(raw, "observation_sha256"),
                tenant_id="TENANT-LAB", asset_id=f"ASSET-{i}", run_id=f"RUN-{i}", now=NOW)
            advice = validate_advice(advisory(obs, "UNKNOWN"), obs)
            self.assertIsNone(candidate_for_policy(obs, advice)["resolution_candidate"])
            observations.append((obs, advice))
        for i, (obs, _) in enumerate(observations):
            for j, (_, advice) in enumerate(observations):
                if i != j:
                    with self.assertRaises(ContractError):
                        candidate_for_policy(obs, advice)

    def test_rejects_advisory_authority_spoofing(self):
        obs = self.check(observed())
        data = advisory(obs)
        data["action_authorized"] = True
        with self.assertRaises(ContractError):
            validate_advice(stamp(data, "advice_sha256"), obs)


if __name__ == "__main__":
    unittest.main()
