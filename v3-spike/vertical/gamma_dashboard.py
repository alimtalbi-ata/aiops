"""Combine independent LAB reports by case identity, never by row position."""
import argparse
import json
import os

from gamma_qualification import snapshot
from gamma_rollup import SPECS, summary
from gamma_rag_score import unique


def domain_results(kind, data, revision):
    """Use the same rubric as replay, with one domain per case, including compound probes."""
    from collections import Counter, defaultdict
    from enterprise_catalog_contract import catalog_projection
    from enterprise_scenarios import CATALOG
    from gamma_quality_evidence import campaign, classify

    campaign(kind, data, revision)
    catalog = catalog_projection()
    domains = {r["incident_type"]: r["domain"] for r in catalog["items"]}
    by_scenario = {row[0]: row[1] for row in CATALOG}
    for links in catalog["scenario_links_by_campaign"].values():
        for link in links:
            domain = domains[link["incident_type"]]
            if by_scenario.setdefault(link["scenario_id"], domain) != domain:
                raise ValueError("ambiguous scenario domain")
    groups = defaultdict(lambda: defaultdict(Counter))
    for key, row in data["results"].items():
        fixture = data["fixtures"][key]
        ids = [fixture["guide"]] if kind == "extended" else fixture["pair"]
        if not isinstance(ids, list) or len(ids) != (1 if kind == "extended" else 2):
            raise ValueError("invalid scenario scope")
        scope = {by_scenario.get(ident) for ident in ids}
        if len(scope) != 1 or None in scope:
            raise ValueError("unresolved or mixed scenario domains")
        group = fixture["condition"] if kind == "uncertainty" else kind
        groups[group][scope.pop()][classify(kind, row, fixture)] += 1
    return groups


def combine(data, advisory=None, rag=None, e25=None):
    cases = {r["input_sha256"]: r for r in data["rows"] if r["expected_checks"] and not r.get("sre_only")}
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
    campaigns, domains = {}, {}
    for name in SPECS:
        if name in sources:
            data = sources.pop(name)
            campaigns.update(summary(name, data, sha))
            domains.update(domain_results(name, data, sha))
    print(json.dumps(dict(combine(snapshot(sha), **sources), campaigns=campaigns, domain_results=domains), ensure_ascii=False))
