"""Offline LAB E25 alias adapter. Run with python -I and the pinned candidate tree."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys
import subprocess

def fixtures():
    from gamma_rag_score import contexts
    from test_enterprise_comparison import ROOT, RUBRIC, catalog, digest, observation
    timeout, = [c for c in catalog() if c[0] == "CRM_TIMEOUT"]
    anchor = observation(timeout, timeout[5])
    cases = list(contexts())
    for c in cases:
        doc, = c["documents"]
        if doc["id"] != RUBRIC[c["metric"]][0]:
            raise ValueError("unexpected guide")
        # A foreign resource's guide is a deliberate negative control.
        other = next(x for x in cases if x["resource"] != c["resource"]
                     and x["documents"][0]["id"] != doc["id"])
        refs = []
        for source in (c, other):
            d, = source["documents"]
            refs.append(dict(citation_id=digest([source["resource"], d]), resource=source["resource"],
                             excerpt=d["text"], observed_evidence=False))
        target = refs[0]["citation_id"]
        candidate = dict(candidate_id=c["case"], temporal_order="OVERLAPPING_OR_SIMULTANEOUS",
                         dependent_resource=ROOT, dependency_resource=c["resource"],
                         evidence_ids=[digest(anchor)] + [s["sha256"] for s in c["signals"]],
                         reference_context=sorted(refs, key=lambda x: x["citation_id"]))
        yield candidate, target


def prepare(rag, bindings=None):
    raw = subprocess.check_output([sys.executable, "-I", __file__, "--fixtures"])
    for candidate, target in json.loads(raw):
        wire, maps, _ = rag.wire_projection(dict(candidates=[candidate]))
        key = rag.digest([candidate, wire])
        if bindings is not None:
            bindings[key] = candidate["candidate_id"]
        yield key, wire, maps["reference_ids"][target]


def assess(rag, wire, target, pair):
    if not isinstance(pair, dict) or set(pair) - {"ANALYST", "CRITIC"}:
        return {"status": "INVALID"}
    result = {}
    for role in ("ANALYST", "CRITIC"):
        if role not in pair:
            return dict(result, status="INCOMPLETE")
        try:
            choice, reviews = rag.validate_wire(pair[role], wire["candidates"], role)
        except (ValueError, TypeError):
            return dict(result, status="INVALID_" + role)
        if choice["verdict"] == "ABSTAIN":
            if role == "ANALYST" and "CRITIC" in pair:
                return {"status": "INVALID_SEQUENCE"}
            return dict(result, status="ABSTAIN_" + role)
        result[role] = dict(verdict=choice["verdict"], reviews=reviews,
                            guide_match=all(v == ("APPLICABLE_CHECK" if k == target else "NOT_APPLICABLE")
                                            for k, v in reviews.items()))
    return dict(result, status="COMPLETE",
                chronology_match=result["CRITIC"]["verdict"] == "CHALLENGE_CANDIDATE")


def report(rag, cases, answers):
    if not isinstance(answers, dict) or answers.keys() - {k for k, _, _ in cases}:
        raise ValueError("unknown context")
    rows = {k: assess(rag, wire, target, answers[k]) if k in answers else {"status": "NOT_RUN"}
            for k, wire, target in cases}
    complete = [r for r in rows.values() if r["status"] == "COMPLETE"]
    return dict(total=len(rows), statuses=Counter(r["status"] for r in rows.values()),
                complete=len(complete), chronology_matches=sum(r["chronology_match"] for r in complete),
                paired_guide_matches=sum(all(r[role]["guide_match"] for role in ("ANALYST", "CRITIC"))
                                         for r in complete), results=rows,
                recommendation="NOT_SCORED", provider_identity_attested=False,
                root_cause="UNKNOWN", operational_decision="DENY")


if __name__ == "__main__":
    if sys.argv[1:] == ["--fixtures"]:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        print(json.dumps(list(fixtures())))
        sys.exit(0)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--export", action="store_true")
    mode.add_argument("--answers", type=argparse.FileType("r"))
    args = parser.parse_args()
    sys.path.insert(0, str(Path(args.candidate).resolve()))
    import rag_model_advisory as rag
    bindings = {}
    cases = list(prepare(rag, bindings))
    output = ({k: w for k, w, _ in cases} if args.export else
              report(rag, cases, rag.strict_json(args.answers.read()) if args.answers else {}))
    if not args.export:
        output["input_by_context"] = bindings
    print(json.dumps(output, sort_keys=True))
