"""Generate isolated E25 probes. Synthetic references, never production runbooks."""
import json
from blind_enterprise_lab import catalog, observation, digest
from test_gamma_compound import campaign
from gamma_scenario_guides import GUIDES

INDEX = {(c[1], c[2]): c[0] for c in catalog()}
if len(INDEX) != 59 or set(INDEX.values()) != set(GUIDES) or len(set(GUIDES.values())) != 59:
    raise ValueError("ambiguous or missing LAB guide")


def probe(label, observations, resource, metric, symptom, order):
    identity = digest([label, observations, resource, metric, symptom])
    refs = []
    name = INDEX[resource, metric]
    alternatives = sorted((asset, key) for (asset, m), key in INDEX.items()
                          if asset != resource and m != metric)
    foreign = alternatives[int(identity[:8], 16) % len(alternatives)]
    for asset, key in [(resource, name), foreign]:
        text = GUIDES[key]
        refs.append(dict(resource=asset, excerpt=text, citation_id=digest([asset, text]), observed_evidence=False))
    candidate = dict(candidate_id=identity, dependency_resource=resource,
                     dependent_resource="LAB-SYNTHETIC-PROBE", temporal_order=order,
                     evidence_ids=sorted(set([digest(symptom)] + [digest(o) for o in observations])),
                     reference_context=sorted(refs, key=lambda x:x["citation_id"]))
    return dict(label=label, guide=name, metric=metric, candidate=candidate, target=refs[0]["citation_id"],
                observations=observations, symptom=symptom)


def fixtures():
    rows = []
    for c in sorted(catalog()):
        signal = observation(c, c[5])
        for tick, order in [(1,"DEPENDENT_OBSERVED_FIRST"), (2,"OVERLAPPING_OR_SIMULTANEOUS"),
                            (3,"DEPENDENCY_OBSERVED_FIRST")]:
            rows.append(probe(c[0], [signal], c[1], c[2], dict(tick=tick, probe="LAB-SYNTHETIC-PROBE"), order))
    excluded = []
    for case in campaign():
        if case["errors"]:
            raise ValueError("compound reference regression")
        label = case["case"] + "/" + case["order"]
        if not case["checks"]:
            excluded.append(label)
        for check in case["checks"]:
            rows.append(probe(label, check["signal_refs"], check["resource"], check["metric"],
                              dict(tick=2, input_sha256=case["input_sha256"], probe="LAB-SYNTHETIC-PROBE"),
                              "OVERLAPPING_OR_SIMULTANEOUS"))
    if len({r["label"] for r in rows if "/" not in r["label"]}) != 59 or len(excluded) != 2:
        raise ValueError("campaign drift")
    return dict(probes=rows, no_supported_path=excluded)


if __name__ == "__main__":
    print(json.dumps(fixtures()))
