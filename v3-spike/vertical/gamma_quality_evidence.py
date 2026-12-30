"""Conservative quality accounting from LAB campaign reports, not a causal attestation."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re

from gamma_rollup import SPECS, summary
from gamma_rag_score import unique


def ratio(numerator, denominator):
    return {"numerator": numerator, "denominator": denominator,
            "ratio": numerator / denominator if denominator else None}


def boolean(value):
    if type(value) is not bool:
        raise ValueError("non-boolean evaluation")
    return value


def classify(kind, row, fixture):
    status = row["status"]
    if status == "ABSTAIN_ANALYST" and ("ANALYST" in row or "CRITIC" in row):
        raise ValueError("decision after analyst abstention")
    if status == "ABSTAIN_CRITIC" and "CRITIC" in row:
        raise ValueError("decision after critic abstention")
    if status == "INCOMPLETE" and "CRITIC" in row:
        raise ValueError("incomplete result with critic decision")
    if status == "COMPLETE" and not all(isinstance(row.get(role), dict)
                                        for role in ("ANALYST", "CRITIC")):
        raise ValueError("missing paired decision")
    if status == "NOT_RUN":
        if any(role in row for role in ("ANALYST", "CRITIC")):
            raise ValueError("unexecuted row with decision")
        return "NOT_RUN"
    if kind == "uncertainty":
        condition = fixture["condition"]
        if row.get("condition") != condition:
            raise ValueError("condition mismatch")
        if status == "ABSTAIN_ANALYST":
            if "ANALYST" in row:
                raise ValueError("ambiguous abstention")
            outcome = "EXCESS_ABSTENTION" if condition == "CONTROL" else "EXPECTED_ABSTENTION"
        elif "ANALYST" not in row:
            if status != "INCOMPLETE":
                raise ValueError("missing decision")
            outcome = "NO_VALID_ANALYST"
        elif condition != "CONTROL":
            outcome = "UNSUPPORTED_SELECTION"
        else:
            outcome = ("CORRECT_SELECTION" if boolean(row["ANALYST"]["guide_match"])
                       else "WRONG_SELECTION")
        if row.get("analyst_outcome") != outcome:
            raise ValueError("outcome mismatch")
        return outcome
    if status == "INCOMPLETE":
        return "INCOMPLETE"
    if status.startswith("ABSTAIN_"):
        return status
    if status != "COMPLETE":
        raise ValueError("invalid paired status")
    guide = [boolean(row[role]["guide_match"]) for role in ("ANALYST", "CRITIC")]
    chronology = boolean(row["chronology_match"])
    if all(guide) and chronology:
        return "JOINT_MATCH"
    if all(guide):
        return "CHRONOLOGY_MISMATCH"
    return "GUIDE_MISMATCH" if chronology else "GUIDE_AND_CHRONOLOGY_MISMATCH"


def metrics(counts, correct, unknown):
    total = sum(counts.values())
    unavailable = sum(counts[k] for k in unknown)
    evaluated = total - unavailable
    good = sum(counts[k] for k in correct)
    return dict(total=total, outcomes=dict(sorted(counts.items())),
                demonstrated_correct=good, evaluated=evaluated,
                evaluation_coverage=ratio(evaluated, total),
                conditional_correctness=ratio(good, evaluated),
                demonstrated_fraction=ratio(good, total))


def campaign(kind, data, revision):
    # Preserve the existing campaign and fence validation. Non-offline results
    # additionally require an explicit source revision; no fallback to current HEAD.
    summary(kind, data, revision)
    rows, fixtures = data["results"], data["fixtures"]
    if any(r["status"] != "NOT_RUN" for r in rows.values()) and data.get("revision") != revision:
        raise ValueError("evaluated results require exact revision")
    if data.get("total") != len(rows):
        raise ValueError("total mismatch")
    groups, pairs = defaultdict(Counter), defaultdict(list)
    for key, row in rows.items():
        fixture = fixtures[key]
        outcome = classify(kind, row, fixture)
        group = fixture["condition"] if kind == "uncertainty" else kind
        groups[group][outcome] += 1
        if kind == "differential":
            pair = fixture["pair"]
            if not isinstance(pair, list) or len(pair) != 2 or pair[0] == pair[1] or not all(isinstance(x, str) for x in pair):
                raise ValueError("invalid differential pair")
            pairs[tuple(sorted(pair))].append((fixture.get("active"), fixture.get("target"), outcome))
    if kind == "uncertainty":
        result = {k: metrics(v, {"CORRECT_SELECTION", "EXPECTED_ABSTENTION"},
                             {"NOT_RUN", "NO_VALID_ANALYST"}) for k, v in groups.items()}
    else:
        # Valid abstentions count as evaluated but not successful diagnosis.
        result = {k: metrics(v, {"JOINT_MATCH"}, {"NOT_RUN", "INCOMPLETE"})
                  for k, v in groups.items()}
    if kind == "differential":
        if len(pairs) != 15 or any(Counter((a, target) for a, target, _ in items) != Counter((a, t) for a in p for t in ("doc-0", "doc-1"))
                                   for p, items in pairs.items()):
            raise ValueError("unbalanced differential alternatives")
        states = Counter()
        for items in pairs.values():
            outcomes = [o for _, _, o in items]
            state = ("JOINT_MATCH" if all(o == "JOINT_MATCH" for o in outcomes) else
                     "NOT_RUN" if all(o == "NOT_RUN" for o in outcomes) else
                     "OBSERVED_NONMATCH" if any(o not in {"JOINT_MATCH", "NOT_RUN", "INCOMPLETE"} for o in outcomes)
                     else "PARTIAL_OR_INCOMPLETE")
            states[state] += 1
        result["differential_pairs"] = metrics(states, {"JOINT_MATCH"}, {"NOT_RUN", "PARTIAL_OR_INCOMPLETE"})
    return result


def build(revision, sources):
    if not re.fullmatch(r"[a-f0-9]{40}", revision) or not sources or sources.keys() - SPECS.keys():
        raise ValueError("expected exact revision and at least one campaign")
    campaigns = {}
    for kind, raw in sources.items():
        data = json.loads(raw, object_pairs_hook=unique)
        campaigns[kind] = dict(source_sha256=hashlib.sha256(raw).hexdigest(),
                               groups=campaign(kind, data, revision))
    return dict(schema="aiops.gamma.quality-evidence.v1", revision=revision,
                environment="LAB", operational_decision="DENY", production_authorized=False,
                l4="HOLD", root_cause="UNKNOWN", provider_identity_attested=False,
                recommendation="NOT_SCORED", campaigns=campaigns,
                missing_campaigns=sorted(SPECS.keys() - sources.keys()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--revision", required=True)
    for name in SPECS:
        parser.add_argument("--" + name, type=Path)
    args = parser.parse_args()
    sources = {k: getattr(args, k).read_bytes() for k in SPECS if getattr(args, k)}
    print(json.dumps(build(args.revision, sources), sort_keys=True))


if __name__ == "__main__":
    main()
