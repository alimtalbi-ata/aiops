"""Offline LAB scoring. Run from v3-spike/vertical with Python 3."""
import csv
import sys
from itertools import combinations
from enterprise_context import P, digest
from enterprise_parametric import PUBLIC_OBSERVATION_FIELDS
from enterprise_observation_correlation import correlate_observations
from enterprise_legacy_observation_review import review_legacy
from test_enterprise_datacenter_scenarios import graph


def catalog():
    from enterprise_scenarios import CATALOG, root_of
    from enterprise_catalog_v2 import SCENARIOS as expanded
    from enterprise_datacenter_scenarios import SCENARIOS as dc
    for row in CATALOG:
        yield (row[0], root_of(row), *row[6:10])
    for row in [*expanded, *dc]:
        yield (row[0], P + row[1], *row[3:7])


def observation(case, value, tick=2):
    return dict(resource=case[1], metric=case[2], unit=case[3], tick=tick,
                occurred_at=f"2026-01-01T09:0{tick}:00Z", value=value,
                classification="MODEL_GENERATED_OBSERVATION", production_authorized=False)


def evaluate(rows, twin):
    """Only public observations and topology cross the evaluation boundary."""
    if any(set(row) != set(PUBLIC_OBSERVATION_FIELDS) for row in rows):
        raise ValueError("private or incomplete observation")
    projection = correlate_observations(rows, twin, through_tick=2)
    canonical = projection["detection_review"]
    legacy = review_legacy(rows, twin, through_tick=2)
    if legacy["occurrences"] != len(projection["unsupported"]):
        raise ValueError("unaccounted observation")
    for result in (projection, canonical, legacy):
        if (result["operational_decision"] != "DENY" or result["production_authorized"]
                or result["action_authorized"] or result.get("causality_established")
                or result.get("root_cause", "UNKNOWN") != "UNKNOWN"):
            raise ValueError("unexpected authority or causal claim")
    # Recompute the expected public observation identities independently.
    latest = {}
    for row in rows:
        key = row["resource"], row["metric"]
        latest[key] = max(latest.get(key, 0), row["tick"])
    hashes = {key: {digest(r) for r in rows if (r["resource"], r["metric"]) == key
                    and r["tick"] == tick} for key, tick in latest.items()}
    signals = {s["event_id"]: s["sha256"] for s in projection["signals"]}
    states = {}
    for review in (canonical, legacy):
        for item in review["assessments"]:
            if item["latest_tick"] is None:
                continue
            key = item["resource"], item["metric"]
            if key in states:
                raise ValueError("ambiguous channel")
            if review is legacy:
                if set(item["sample_sha256"]) != hashes[key] or item["application_id"] or item["user_id"]:
                    raise ValueError("unbound legacy evidence")
            else:
                ids = {"model-observation-" + h[:32] for h in hashes[key]}
                refs = item["signal_refs"]
                if ({r["event_id"] for r in refs} != ids or len(refs) != len(ids)
                        or any(signals.get(r["event_id"]) != r["sha256"] for r in refs)
                        or item["root_cause"] != "UNKNOWN"):
                    raise ValueError("unbound canonical evidence")
            states[key] = item["disposition"]
    if set(states) != set(latest):
        raise ValueError("missing or unexpected series")
    return states


ALERT = {"UNCORROBORATED_ALERT", "UNCORROBORATED_MODELED_ALERT"}
NORMAL = {"WITHIN_MODELED_RANGE", "WITHIN_REVIEW_RANGE", "BELOW_REVIEW_THRESHOLD"}


def campaign():
    twin = graph()
    cases = sorted(catalog())
    if (len(cases) != 59 or len({c[0] for c in cases}) != 59
            or len({c[1:3] for c in cases}) != 59):
        raise ValueError("catalog changed or indistinguishable series")
    summary = {}
    failures = []
    for i, case in enumerate(cases):
        key = case[1:3]
        normal, fault = observation(case, case[4]), observation(case, case[5])
        stale = observation(case, case[5], 1)
        neighbors = [cases[(i+j) % len(cases)] for j in range(1, 6)]
        noise = [observation(c, c[4]) for c in neighbors]
        tests = {"fault": ([fault], ALERT), "nominal": ([normal], NORMAL),
                 "noise": ([*noise[:2], fault, *noise[2:], fault], ALERT),
                 "missing": ([stale, *noise], {"NO_CURRENT_SAMPLE"}),
                 "conflict": ([normal, fault], {"CONFLICTING_SAMPLES"})}
        report = dict(scenario=case[0], resource=case[1], metric=case[2], pair_hits=0)
        for label, (batch, allowed) in tests.items():
            states = evaluate(batch, twin)
            report[label] = states.get(key, "ABSENT")
            if report[label] not in allowed or any(
                    state not in NORMAL for k, state in states.items() if k != key):
                failures.append((case[0], label, states))
        # Exploratory midpoint only. No outage label is assigned to this value.
        mid = (case[4] + case[5]) / 2
        if case[3] in ("bytes", "count", "binary", "messages"):
            mid = round(mid)
        report["midpoint"] = mid if mid not in case[4:6] else ""
        report["midpoint_state"] = (evaluate([observation(case, mid)], twin)[key]
                                    if report["midpoint"] != "" else "N/A")
        summary[case[0]] = report
    for a, b in combinations(cases, 2):
        states = evaluate([observation(b, b[5]), observation(a, a[5])], twin)
        if set(states) != {a[1:3], b[1:3]} or not all(v in ALERT for v in states.values()):
            failures.append((a[0], b[0], states))
        else:
            for case in (a, b):
                summary[case[0]]["pair_hits"] += 1
    return list(summary.values()), failures


if __name__ == "__main__":
    reports, errors = campaign()
    writer = csv.DictWriter(sys.stdout, fieldnames=list(reports[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(reports)
    if errors:
        print(len(errors), errors[:5], file=sys.stderr)
        sys.exit(1)
