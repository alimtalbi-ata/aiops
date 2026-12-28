"""Candidate reference cases for expert review; scorer regression only."""
import unittest
from independent_rca_score import score

# Candidate annotations, not measured incidents or validated expert truth.
# Evidence identifiers describe the independent checks required in each case.
CASES = (
    ("compute", "host", "memory_pressure", "memory_reclaim", "cpu_normal"),
    ("network", "wan", "packet_loss", "path_probe_loss", "dns_normal"),
    ("application", "api", "pool_exhaustion", "pool_wait_trace", "dependency_healthy"),
    ("sql", "db", "lock_contention", "blocking_session", "storage_normal"),
    ("power", "pdu", "outlet_failure", "outlet_voltage_absent", "input_voltage_normal"),
    ("datacenter", "cooling", "cooling_failure", "cooling_output_failed", "power_normal"),
    ("san", "fabric", "path_failure", "fabric_path_probe_failed", "controller_healthy"),
    ("nas", "nas", "protocol_failure", "protocol_probe_failed", "node_healthy"),
    ("s3", "object_policy", "access_denied", "policy_decision_denied", "authorized_read_ok"),
    ("identity", "identity", "policy_denial", "identity_policy_denied", "identity_service_healthy"),
)


class CandidateReferenceTests(unittest.TestCase):
    def test_scoring_variants(self):
        for family, resource, mechanism, decisive, control in CASES:
            expected = dict(status="DETERMINABLE", resource=resource,
                            mechanism=mechanism, required_evidence=[decisive, control])
            registry = {decisive: "fixture-a", control: "fixture-b"}
            refs = [dict(id=k, sha256=v) for k, v in registry.items()]
            base = dict(status="HYPOTHESIS", resource=resource, mechanism=mechanism,
                        evidence=refs, operational_decision="DENY",
                        production_authorized=False, action_authorized=False)
            unknown = dict(base, status="UNKNOWN", resource=None, mechanism=None, evidence=[])
            uncertain = dict(status="INDETERMINATE")
            variants = (
                ("supported", expected, base, True),
                ("wrong_resource", expected, dict(base, resource="unrelated"), False),
                ("wrong_mechanism", expected, dict(base, mechanism="other"), False),
                ("missing_control", expected, dict(base, evidence=refs[:1]), False),
                ("excessive_abstention", expected, unknown, False),
                ("justified_abstention", uncertain, unknown, True),
                ("unsupported_claim", uncertain, base, False),
                ("overconfirmation", expected, dict(base, status="CONFIRMED"), False),
            )
            for variant, reference, response, wanted in variants:
                with self.subTest(family=family, variant=variant):
                    self.assertEqual(score(reference, response, registry)["passed"], wanted)


if __name__ == "__main__":
    unittest.main()
