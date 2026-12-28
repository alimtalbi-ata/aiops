"""Combine independent LAB reports by case identity, never by row position."""
import argparse
import json
import os

from gamma_qualification import snapshot
from gamma_rollup import SPECS, summary
from gamma_rag_score import unique


def combine(data, advisory=None, rag=None, e25=None):
    cases = {r["input_sha256"]: r for r in data["rows"] if r["expected_checks"]}
    if len(cases) != 24:
        raise ValueError("unexpected campaign")
    reports = {}
    for kind, source in (("IA", advisory), ("RAG", rag), ("E25", e25)):
        if source is None:
            continue
        if source["root_cause"] != "UNKNOWN" or source["operational_decision"] != "DENY":
            raise ValueError("invalid LAB boundary")
        rows = source["results"]
        if kind == "IA":
            index = {(r["scenario"], r["variant"], r["projection_sha256"]): k for k, r in cases.items()}
            values = {index[r["scenario"], r["variant"], r["projection_sha256"]]:
                      dict(status=r["outcome"], review=r["review"]) for r in rows}
        elif kind == "RAG":
            values = {k: dict(status=v) for k, v in rows.items()}
        else:
            binding = source["input_by_context"]
            if binding.keys() != rows.keys():
                raise ValueError("inconsistent E25 contexts")
            values = {binding[k]: dict(v, context=k) for k, v in rows.items()}
        if len(rows) != len(cases) or values.keys() != cases.keys():
            raise ValueError("missing, duplicate or unrelated cases")
        reports[kind] = values
    return dict(data, evaluations=reports)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("advisory", "rag", "e25", *SPECS):
        parser.add_argument("--"+name, type=argparse.FileType("r"))
    args = parser.parse_args()
    sources = {k: json.load(v, object_pairs_hook=unique) for k, v in vars(args).items() if v}
    sha = os.environ["GITHUB_SHA"]
    campaigns = {}
    for name in SPECS:
        if name in sources:
            campaigns.update(summary(name, sources.pop(name), sha))
    print(json.dumps(dict(combine(snapshot(sha), **sources), campaigns=campaigns), ensure_ascii=False))
