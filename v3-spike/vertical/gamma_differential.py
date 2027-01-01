"""Matched LAB controls on the same asset. No target label crosses the wire."""
from itertools import combinations
import json
import sys
from blind_enterprise_lab import catalog, digest, observation
from enterprise_context import ROOT
from gamma_scenario_guides import GUIDES


def fixtures():
    for a, b in combinations(sorted(catalog()), 2):
        if a[1] != b[1] or a[1] == ROOT:
            continue
        for active in (a, b):
            samples = [dict(observation(c, c[5] if c == active else c[4]), baseline=c[4])
                       for c in (a, b)]
            for order in ((a, b), (b, a)):
                refs = [dict(resource=c[1], excerpt=GUIDES[c[0]], citation_id=f"doc-{i}",
                             observed_evidence=False) for i, c in enumerate(order)]
                candidate = dict(candidate_id=digest([samples, refs]), dependency_resource=a[1],
                                 dependent_resource="LAB-SYNTHETIC-PROBE",
                                 temporal_order="OVERLAPPING_OR_SIMULTANEOUS",
                                 evidence_ids=[digest(s) for s in samples], reference_context=refs)
                yield dict(candidate=candidate, samples=samples, pair=[a[0], b[0]],
                           target=refs[order.index(active)]["citation_id"], active=active[0])


def uncertainty():
    by_name = {c[0]: c for c in catalog()}

    def sample(c, fault):
        return dict(observation(c, c[5] if fault else c[4]), baseline=c[4])

    for item in fixtures():
        yield dict(item, condition="CONTROL")
        a, b = (by_name[k] for k in item["pair"])
        if item["active"] != a[0]:
            continue
        for condition, samples in (
            ("MISSING", [sample(a, False)]),
            ("CONFLICT", [sample(a, True), sample(a, False), sample(b, False)]),
            ("BOTH", [sample(a, True), sample(b, True)]),
        ):
            candidate = dict(item["candidate"], evidence_ids=[digest(s) for s in samples])
            candidate["candidate_id"] = digest([samples, candidate["reference_context"]])
            yield dict(candidate=candidate, samples=samples, pair=item["pair"],
                       target=None, condition=condition)


if __name__ == "__main__":
    print(json.dumps(list(uncertainty() if "--uncertainty" in sys.argv else fixtures())))
