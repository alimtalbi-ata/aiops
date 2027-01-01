"""Catalog replay: causal abstention regression, not independent RCA accuracy."""
import unittest
from blind_enterprise_lab import catalog, observation
from test_independent_rca_adapter import review_public
from test_enterprise_datacenter_scenarios import graph
from enterprise_context import ROOT
from test_enterprise_service_differential import sample
from independent_rca_score import score


def campaign():
    twin = graph()
    cases = sorted(catalog())
    if len(cases) != 59 or len({c[0] for c in cases}) != 59:
        raise ValueError("catalog changed")
    for case in cases:
        symptom = sample(ROOT, "request_timeout_rate", "percent", 41)
        # Exclude overlapping series to avoid silently replacing the fixed symptom.
        if case[1:3] == (symptom["resource"], symptom["metric"]):
            yield case[0], "overlapping_symptom", None
            continue
        fault = observation(case, case[5])
        normal = observation(case, case[4])
        for variant, context in (
            ("fault", [fault]),
            ("nominal", [normal]),
            ("missing", []),
            ("duplicate", [fault, fault]),
            ("stale", [observation(case, case[5], 1)]),
            ("conflict", [fault, normal]),
        ):
            reports, registry = review_public([symptom, *context], twin)
            # Other application alerts may legitimately yield additional reports.
            # No report may promote modeled co-occurrence to established causality.
            if not reports:
                raise ValueError("fixed symptom lost")
            passed = all(score({"status": "INDETERMINATE"}, r, registry)["passed"]
                         for r in reports)
            yield case[0], variant, passed


class CatalogReplayTests(unittest.TestCase):
    def test_public_catalog(self):
        rows = list(campaign())
        self.assertEqual(len({r[0] for r in rows}), 59)
        self.assertTrue(any(r[2] is True for r in rows))
        self.assertEqual([r for r in rows if r[2] is False], [])


if __name__ == "__main__":
    import csv
    import sys
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(["scenario", "variant", "causal_abstention_pass"])
    rows = list(campaign())
    writer.writerows(rows)
    sys.exit(int(any(r[2] is False for r in rows)))
