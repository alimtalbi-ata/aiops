"""Matched LAB controls on the same asset. No target label crosses the wire."""
from itertools import combinations
import json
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


if __name__ == "__main__":
    print(json.dumps(list(fixtures())))
