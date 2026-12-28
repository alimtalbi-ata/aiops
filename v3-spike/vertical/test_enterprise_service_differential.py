"""Fixed symptom, independent technical contexts, no private scenario labels."""
import csv
import sys
import unittest
from enterprise_context import P, ROOT, digest
from enterprise_legacy_observation_review import differential_checks, review_legacy
from enterprise_observation_correlation import correlate_observations
from test_enterprise_datacenter_scenarios import graph

CASES = [
    ("NETWORK", "WAN", "packet_loss", "percent", 24, 0),
    ("DNS", "DNS-PAR", "dns_failure_rate", "percent", 36, 1),
    ("TLS", "TLS-PAY", "remaining_validity_days", "days", 2, 60),
    ("STORAGE", "SANVOL-PAR", "io_latency_ms", "ms", 95, 4),
    ("IDENTITY", "IDENTITY", "auth_failure_rate", "percent", 54, 2),
    ("APP_DEPENDENCY", "CACHE-PAY", "connection_failure_rate", "percent", 27, 0),
]


def sample(resource, metric, unit, value, tick=2):
    return dict(resource=resource, metric=metric, unit=unit, value=value,
                occurred_at=f"2026-01-01T10:0{tick}:00Z", tick=tick,
                classification="MODEL_GENERATED_OBSERVATION", production_authorized=False)


def evaluate(rows, twin):
    projection = correlate_observations(rows, twin, through_tick=2)
    legacy = review_legacy(rows, twin, through_tick=2)
    return differential_checks(legacy, projection, twin)


def campaign():
    twin = graph()
    symptom = sample(ROOT, "request_timeout_rate", "percent", 41)
    unrelated = sample(P+"NET-LYO", "packet_loss", "percent", 60)
    results = []
    for family, node, metric, unit, high, normal in CASES:
        alert = sample(P+node, metric, unit, high)
        control = sample(P+node, metric, unit, normal)
        for variant, context, expected in (
                ("positive", [alert], family),
                ("duplicate_and_noise", [unrelated, alert, alert], family),
                ("missing", [unrelated], ""),
                ("nominal", [control], ""),
                ("conflicting", [alert, control], ""),
                ("stale", [sample(P+node, metric, unit, high, 1)], "")):
            report, = evaluate([symptom, *context], twin)
            checks = report["checks"]
            actual = "+".join(c["family"] for c in checks)
            if (report["root_cause"] != "UNKNOWN" or report["causality_established"]
                    or report["action_authorized"] or report["production_authorized"]
                    or report["operational_decision"] != "DENY"
                    or report["sample_sha256"] != [digest(symptom)]):
                raise ValueError("unverified result")
            for c in checks:
                if (c["resource"] != P+node or not c["possible_paths"]
                        or [r["event_id"] for r in c["signal_refs"]] != ["model-observation-"+digest(alert)[:32]]):
                    raise ValueError("unbound check")
            results.append(dict(symptom_sha256=digest(symptom), domain=family, variant=variant,
                                expected=expected or "NONE", actual=actual or "NONE", match=actual==expected))
    return results


class ServiceDifferentialTests(unittest.TestCase):
    def test_six_domains(self):
        rows = campaign()
        self.assertEqual(len(rows), 36)
        self.assertEqual([r for r in rows if not r["match"]], [])

    def test_concurrent_checks_and_no_subject_invention(self):
        twin = graph()
        inputs = [sample(P+n, m, u, v) for _,n,m,u,v,_ in CASES]
        self.assertEqual(evaluate(inputs, twin), [])
        result, = evaluate(inputs+[sample(ROOT, "request_timeout_rate", "percent", 41)], twin)
        self.assertEqual(result["subject_binding"], "UNAVAILABLE")
        self.assertCountEqual([c["family"] for c in result["checks"]], [c[0] for c in CASES])
        dns, = [c for c in result["checks"] if c["family"]=="DNS"]
        self.assertEqual(list(dns["possible_paths"]), [P+"APP-PAY"])


if __name__ == "__main__":
    rows = campaign()
    writer = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    sys.exit(int(not all(r["match"] for r in rows)))
