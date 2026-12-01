"""DNS bridge integration contract with REAL production validation modules.

Only the external Core reader and minimal topology are in-memory LAB doubles.
No mock injection into sys.modules and no network/Worker execution.
Execute from repository root with:
python -m unittest -v v3-spike/qa/test_dns_incident_adapter_real_modules.py
"""
import copy
from datetime import datetime, timezone
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "vertical"))

from dns_incident_adapter import advise, observe
from dns_measurement import ROOT, validate as validate_dns
from enterprise_context import digest
from evidence_retrieval import index_references

NOW = datetime(2026, 11, 29, 20, 1, 30, tzinfo=timezone.utc)
TARGET = "a" * 32
RUN = "RUN-0123456789ABCDEF"
INCIDENT = "INC-CI-INGEST-" + "b" * 32
TENANT = "synthetic-demo"


class LabGraph:
    """Graph only: verifies root identity; production normalize/measure stays real."""
    nodes = {ROOT: {"node_id": ROOT, "type": "dns", "name": "DNS Paris", "site": "Paris"}}
    edges = []

    def validate_signal(self, root, scope):
        if root != ROOT or scope["asset_id"] != ROOT:
            raise ValueError("foreign DNS scope")

    def scope(self, root):
        if root != ROOT:
            raise ValueError("foreign graph scope")
        return {"applications": {"NODE-CI-ENT-APP-PAY"}}


def measurement(phase):
    success = phase == "baseline"
    code = "NOERROR_EXPECTED_A" if success else "SERVFAIL"
    return validate_dns({
        "classification": "MEASURED_LOOPBACK_DNS_COMPONENT",
        "method": "UDP_FIXED_A_PROBE_5",
        "phase": phase,
        "target": TARGET,
        "window": {
            "queries": 5, "successes": 5 if success else 0,
            "failures": 0 if success else 5,
            "failure_rate_pct": 0 if success else 100,
            "median_latency_ms": 1.0,
            "samples": [{"status": code, "latency_ms": 1.0} for _ in range(5)],
        },
    })


def canonical_context():
    times = ("2026-11-29T20:00:00Z", "2026-11-29T20:01:00Z")
    refs = [
        {"evidence_id": "EV-BASELINE", "payload_hash": "a" * 64},
        {"evidence_id": "EV-INCIDENT", "payload_hash": "b" * 64},
    ]
    rows = []
    for phase, at, ref in zip(("baseline", "incident"), times, refs):
        rows.append({
            **ref,
            "signal": {
                "event_id": f"dns-{TARGET}-{phase}",
                "source": "metric:lab-dns-probe",
                "tenant": TENANT,
                "enterprise": {
                    "asset_id": ROOT, "occurred_at": at,
                    "dns_measurement": measurement(phase),
                },
            },
        })
    core = {
        "production_authorized": False,
        "run": {
            "run_id": RUN, "incident_id": INCIDENT,
            "mode": "DEMO", "status": "CREATED",
        },
    }
    context = {
        "classification": "SYNTHETIC_LAB_CONTEXT",
        "run_id": RUN, "root": ROOT, "production_authorized": False,
        "policy": "DENY", "evidence": copy.deepcopy(refs),
        "verified_signals": rows,
    }
    return core, context


def model_review(diagnostic, state="CANDIDATE_ONLY"):
    refs = sorted(index_references(diagnostic["evidence"]))
    positive = state == "CANDIDATE_ONLY"
    disputed = state == "DISPUTED"
    analyst = {
        "candidate_id": "C001" if positive or disputed else None,
        "evidence_ids": refs if positive or disputed else [],
        "verdict": "SELECT_CANDIDATE" if positive or disputed else "ABSTAIN",
    }
    critic = ({
        "candidate_id": "C001", "evidence_ids": refs,
        "verdict": "CHALLENGE_CANDIDATE" if disputed else "AGREE_CANDIDATE",
    } if positive or disputed else None)
    inv = [{
        "role": "ANALYST", "status": "VALIDATED", "request_count": 1,
        "retry_count": 0, "model": "analyst-model",
    }]
    if critic:
        inv.append({
            "role": "CRITIC", "status": "VALIDATED", "request_count": 1,
            "retry_count": 0, "model": "critic-model",
        })
    review = {
        "classification": "SYNTHETIC_DNS_DUAL_MODEL_REVIEW",
        "run_id": diagnostic["run_id"],
        "incident_id": diagnostic["incident_id"],
        "diagnostic_sha256": diagnostic["diagnostic_sha256"],
        "state": state,
        "analyst": analyst, "critic": critic, "invocations": inv,
        "observed_evidence": copy.deepcopy(diagnostic["evidence"]),
        "root_cause": "UNKNOWN", "causality_established": False,
        "action_authorized": False, "production_authorized": False,
        "operational_decision": "DENY",
    }
    review["review_sha256"] = digest(review)
    return review


class RealDNSContract(unittest.TestCase):
    def setUp(self):
        self.core, self.ctx = canonical_context()

    def observation(self):
        def read(rid):
            if rid != RUN:
                raise ValueError("unrecognized run")
            return self.core, self.ctx

        return observe(read, LabGraph(), run_id=RUN, tenant_id=TENANT, now=NOW)

    def test_positive_selected_never_authorizes(self):
        obs, diag, wire = self.observation()
        self.assertEqual(diag["state"], "CANDIDATE_ONLY")
        self.assertEqual(wire["incident_type"], "DNS_SERVFAIL")
        advice, handoff = advise(obs, diag, model_review(diag))
        self.assertEqual(advice.state, "CANDIDATE_ONLY")
        self.assertEqual(handoff["resolution_candidate"], "RESET_LAB_DNS_FIXTURE")
        self.assertIs(handoff["action_authorized"], False)
        self.assertIsNone(handoff["worker_submission"])

    def test_abstain_has_no_candidate(self):
        obs, diag, _ = self.observation()
        advice, handoff = advise(obs, diag, model_review(diag, "UNKNOWN"))
        self.assertEqual(advice.state, "UNKNOWN")
        self.assertIsNone(handoff["resolution_candidate"])

    def test_disputed_has_no_candidate(self):
        obs, diag, _ = self.observation()
        advice, handoff = advise(obs, diag, model_review(diag, "DISPUTED"))
        self.assertEqual(advice.state, "DISPUTED")
        self.assertIsNone(handoff["resolution_candidate"])

    def test_stale_evidence_rejected_by_real_validator(self):
        with self.assertRaises(ValueError):
            observe(lambda _: (self.core, self.ctx), LabGraph(),
                    run_id=RUN, tenant_id=TENANT,
                    now=datetime(2026, 11, 29, 20, 11, tzinfo=timezone.utc))

    def test_wrong_tenant_rejected(self):
        with self.assertRaises(ValueError):
            observe(lambda _: (self.core, self.ctx), LabGraph(),
                    run_id=RUN, tenant_id="other-tenant", now=NOW)

    def test_invalid_incident_identity_rejected(self):
        self.core["run"]["incident_id"] = "INC-OTHER"
        with self.assertRaises(ValueError):
            self.observation()

    def test_evidence_tamper_rejected_by_upstream_diagnostic(self):
        self.ctx["verified_signals"][0]["payload_hash"] = "f" * 64
        with self.assertRaises(ValueError):
            self.observation()

    def test_duplicate_phase_rejected_by_upstream_diagnostic(self):
        row = self.ctx["verified_signals"][1]
        row["signal"]["enterprise"]["dns_measurement"]["phase"] = "baseline"
        with self.assertRaises(ValueError):
            self.observation()

    def test_partial_evidence_stays_unknown(self):
        self.ctx["verified_signals"].pop()
        self.ctx["evidence"].pop()
        obs, diag, _ = self.observation()
        self.assertEqual(diag["state"], "UNKNOWN")
        handoff = advise(obs, diag, model_review(diag, "UNKNOWN"))[1]
        self.assertIsNone(handoff["resolution_candidate"])

    def test_modified_review_digest_rejected(self):
        obs, diag, _ = self.observation()
        review = model_review(diag)
        review["incident_id"] = "INC-OTHER"
        with self.assertRaises(ValueError):
            advise(obs, diag, review)

    def test_rehashed_cross_incident_rejected(self):
        obs, diag, _ = self.observation()
        review = model_review(diag)
        review["incident_id"] = "INC-OTHER"
        review["review_sha256"] = digest({
            k: v for k, v in review.items() if k != "review_sha256"
        })
        with self.assertRaises(ValueError):
            advise(obs, diag, review)

    def test_positive_missing_critic_rejected(self):
        obs, diag, _ = self.observation()
        review = model_review(diag)
        review["invocations"].pop()
        review["review_sha256"] = digest({
            k: v for k, v in review.items() if k != "review_sha256"
        })
        with self.assertRaises(ValueError):
            advise(obs, diag, review)

    def test_positive_repeated_model_rejected(self):
        obs, diag, _ = self.observation()
        review = model_review(diag)
        review["invocations"][1]["model"] = "analyst-model"
        review["review_sha256"] = digest({
            k: v for k, v in review.items() if k != "review_sha256"
        })
        with self.assertRaises(ValueError):
            advise(obs, diag, review)

    def test_no_mutation(self):
        original = copy.deepcopy((self.core, self.ctx))
        obs, diag, _ = self.observation()
        advise(obs, diag, model_review(diag))
        self.assertEqual((self.core, self.ctx), original)


    def test_coexisting_dns_cpu_storage_sql_owned_measurements(self):
        """Actual UDP/process/quota/pool probes; only Core/Graph reader doubles.

        Controller restorations below are test stimulus, never Policy or Worker.
        The advisory UNKNOWN envelope is a test fixture, not an LLM invocation.
        """
        from contextlib import ExitStack
        import time
        import uuid
        from lab_dns_fixture import DNSFixture
        from lab_capacity_fixtures import CapacityFixture, SPECS
        from dns_component_verify import verify_dns
        from incident_adapter_contract import (
            SCHEMA, ADVICE_CLASSIFICATION, LAB_CLASSIFICATION, ContractError,
            validate_observation, validate_advice, candidate_for_policy, _digest,
        )

        def timestamp():
            return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

        def run_id():
            return "RUN-" + uuid.uuid4().hex[:16].upper()

        resources = {
            "CPU_SATURATION": "NODE-CI-ENT-LINUX-PAR",
            "DISK_CAPACITY": "NODE-CI-ENT-STORAGE-PAR",
            "DB_CONNECTION_SATURATION": "NODE-CI-ENT-DB-PAY",
        }
        expected_fault = {
            "CPU_SATURATION": {"load_process_active": True},
            "DISK_CAPACITY": {"used_bytes": 61440, "free_bytes": 4096, "quota_bytes": 65536},
            "DB_CONNECTION_SATURATION": {"active_connections": 3, "query_ok": False},
        }
        with ExitStack() as stack:
            dns = stack.enter_context(DNSFixture())
            capacities = {kind: stack.enter_context(CapacityFixture(kind, orchestrated=True))
                          for kind in SPECS}
            targets = [dns.target_id] + [t.target_id for t in capacities.values()]
            self.assertEqual(len(set(targets)), 4)
            dns_before = dns.probe()
            baseline = {kind: target.probe() for kind, target in capacities.items()}
            at_before = timestamp()
            self.assertEqual(dns_before["successes"], 5)
            self.assertEqual(baseline["CPU_SATURATION"], {"load_process_active": False})
            self.assertEqual(baseline["DISK_CAPACITY"], {"used_bytes": 0, "free_bytes": 65536, "quota_bytes": 65536})
            self.assertEqual(baseline["DB_CONNECTION_SATURATION"], {"active_connections": 0, "query_ok": True})
            # The DNS diagnostic's existing contract uses second-precision UTC.
            time.sleep(1.05)
            dns.inject()
            for kind in ("DISK_CAPACITY", "DB_CONNECTION_SATURATION", "CPU_SATURATION"):
                capacities[kind].inject()
            dns_fault = dns.probe()
            faults = {kind: target.probe() for kind, target in capacities.items()}
            at_fault = timestamp()
            self.assertLess(at_before, at_fault)
            self.assertEqual(faults, expected_fault)
            self.assertEqual([x["status"] for x in dns_fault["samples"]], ["SERVFAIL"] * 5)

            # Use existing DNS diagnostic and adapter with actual measured windows.
            core, ctx = canonical_context()
            rid = run_id()
            core["run"]["run_id"] = ctx["run_id"] = rid
            core["run"]["incident_id"] = "INC-CI-INGEST-" + uuid.uuid4().hex
            for row, phase, at, window in zip(ctx["verified_signals"],
                    ("baseline", "incident"), (at_before, at_fault), (dns_before, dns_fault)):
                sig = row["signal"]
                sig["event_id"] = "dns-" + dns.target_id + "-" + phase
                sig["enterprise"]["occurred_at"] = at
                sig["enterprise"]["dns_measurement"] = validate_dns({
                    "classification": "MEASURED_LOOPBACK_DNS_COMPONENT",
                    "method": "UDP_FIXED_A_PROBE_5", "phase": phase,
                    "target": dns.target_id, "window": window,
                })
                row["payload_hash"] = digest(sig)
            ctx["evidence"] = [{k: row[k] for k in ("evidence_id", "payload_hash")}
                               for row in ctx["verified_signals"]]
            def read(ident):
                if ident != rid: raise ValueError("foreign DNS run")
                return copy.deepcopy((core, ctx))
            now = datetime.now(timezone.utc)
            dns_obs, diag, _ = observe(read, LabGraph(), run_id=rid, tenant_id=TENANT, now=now)
            self.assertEqual(diag["state"], "CANDIDATE_ONLY")
            self.assertIs(diag["llm_inference_performed"], False)
            dns_advice, dns_handoff = advise(dns_obs, diag, model_review(diag, "UNKNOWN"))
            observations = [(dns_obs, dns_advice, dns_handoff)]

            for kind, target in capacities.items():
                scope = {"tenant_id": TENANT, "asset_id": resources[kind], "run_id": run_id()}
                raw = {"schema": SCHEMA, "classification": LAB_CLASSIFICATION,
                       **scope, "incident_id": "INC-CI-INGEST-" + uuid.uuid4().hex,
                       "incident_type": kind, "mode": "DEMO",
                       "window_start": at_before, "window_end": at_fault,
                       "evidence": [{**scope, "ref_id": "EV-" + uuid.uuid4().hex,
                                     "sha256": _digest({"target": target.target_id, "probe": probe, "at": at}),
                                     "observed_at": at}
                                    for probe, at in ((baseline[kind], at_before), (faults[kind], at_fault))],
                       "production_authorized": False, "action_authorized": False, "operational_decision": "DENY"}
                obs = validate_observation({**raw, "observation_sha256": _digest(raw)}, **scope, now=now)
                data = {"schema": SCHEMA, "classification": ADVICE_CLASSIFICATION,
                        "observation_sha256": obs.observation_sha256, "state": "DIAGNOSIS_ONLY",
                        "hypothesis": "Measured LAB fixture degradation", "resolution_candidate": None,
                        "evidence_refs": sorted(e.ref_id for e in obs.evidence),
                        "production_authorized": False, "action_authorized": False, "operational_decision": "DENY"}
                advice = validate_advice({**data, "advice_sha256": _digest(data)}, obs)
                observations.append((obs, advice, candidate_for_policy(obs, advice)))

            self.assertEqual(len({o.run_id for o, _, _ in observations}), 4)
            for i, (obs, _, handoff) in enumerate(observations):
                self.assertIs(handoff["action_authorized"], False)
                self.assertIs(handoff["production_authorized"], False)
                self.assertIsNone(handoff["worker_submission"])
                self.assertIsNone(handoff["resolution_candidate"])
                for j, (_, advice, _) in enumerate(observations):
                    if i != j:
                        with self.assertRaises(ContractError):
                            candidate_for_policy(obs, advice)
            # All four faults are still present before any local test restoration.
            self.assertEqual({k: t.probe() for k, t in capacities.items()}, expected_fault)
            self.assertEqual(dns.probe()["successes"], 0)
            self.assertTrue(all(t.attempts == 0 for t in capacities.values()))
            # Local controller only, no Policy/Temporal/Worker or real model.
            for kind in ("CPU_SATURATION", "DISK_CAPACITY", "DB_CONNECTION_SATURATION"):
                t = capacities[kind]
                t.restore(target_id=t.target_id, action=t.action)
            dns.restore()
            after = {kind: target.probe() for kind, target in capacities.items()}
            self.assertEqual(after, baseline)
            self.assertTrue(all(t.attempts == 1 for t in capacities.values()))
            verdict = verify_dns(dns_fault, dns.probe(), original_run=rid,
                                 comparison_run=run_id(), target_id=dns.target_id)
            self.assertEqual(verdict["status"], "RECOVERED")
            self.assertIs(verdict["provenance_attested"], False)
            print("MIXED_COMPONENT_PROBES DNS CPU DISK SQL PASS; 12 cross-run substitutions refused; controller only; no AI or Worker", flush=True)


if __name__ == "__main__":
    unittest.main()
