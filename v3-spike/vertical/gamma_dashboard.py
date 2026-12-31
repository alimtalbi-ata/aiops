"""Combine independent LAB reports by case identity, never by row position."""
import argparse
import hashlib
import json
import os

from gamma_qualification import snapshot
from gamma_rollup import SPECS, summary
from gamma_rag_score import unique, contexts, report as rag_report


def scenario_domains():
    """Use one catalogue for the replay and the individual CMDB and advisory cases."""
    from enterprise_catalog_contract import catalog_projection
    from enterprise_scenarios import CATALOG

    catalog = catalog_projection()
    domains = {r["incident_type"]: r["domain"] for r in catalog["items"]}
    by_scenario = {}
    for scenario, domain, *_ in CATALOG:
        if by_scenario.setdefault(scenario, domain) != domain:
            raise ValueError("ambiguous scenario domain")
    for links in catalog["scenario_links_by_campaign"].values():
        for link in links:
            domain = domains[link["incident_type"]]
            if by_scenario.setdefault(link["scenario_id"], domain) != domain:
                raise ValueError("ambiguous scenario domain")
    return by_scenario


def declared_models(receipts):
    """Project validated role identifiers only. No provider attestation."""
    result = {}
    for role in ("ANALYST", "CRITIC"):
        receipt = receipts.get(role)
        if (isinstance(receipt, dict) and receipt.get("role") == role
                and receipt.get("status") == "VALIDATED" and receipt.get("model")):
            result[role] = {field: receipt[field] for field in ("model", "model_version", "prompt_version")
                            if isinstance(receipt.get(field), str)}
    return result


def domain_results(kind, data, revision, trials=None):
    """Use the same rubric as replay, with one domain per case, including compound probes."""
    from collections import Counter, defaultdict
    from gamma_quality_evidence import campaign, classify

    campaign(kind, data, revision)
    by_scenario = scenario_domains()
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
        domain, outcome = scope.pop(), classify(kind, row, fixture)
        groups[group][domain][outcome] += 1
        if trials is not None and outcome != "NOT_RUN":
            binding = json.dumps([key, fixture], sort_keys=True, separators=(",", ":")).encode()
            trials.append(dict(channel=group, domain=domain, outcome=outcome, ref="/".join(ids),
                               case_sha256=hashlib.sha256(binding).hexdigest(),
                               models=declared_models(row.get("receipts", {}))))
    return groups


def rag_comparison(cases, raw):
    """Rescore only submitted answers against the exact SRE reference inputs."""
    if len(raw) > 1024 * 1024:
        raise ValueError("answer batch exceeds 1 MiB")
    def invalid_number(value):
        raise ValueError("non-finite answer value")
    answers = json.loads(raw, object_pairs_hook=unique, parse_constant=invalid_number)
    refs = list(contexts())
    if len(refs) != 24 or {c["case"] for c in refs} != cases.keys():
        raise ValueError("RAG scope differs from SRE targets")
    for ref in refs:
        row = cases[ref["case"]]
        check, = row["checks"]
        citations = [[ref["resource"], d["id"], d["version"], d["sha256"]] for d in ref["documents"]]
        if (row["root_cause"] != "UNKNOWN" or row["guidance_match"] is not True
                or row["detection_match"] is not True or row["check_match"] is not True
                or (check["resource"], check["metric"]) != (ref["resource"], ref["metric"])
                or check["signal_refs"] != ref["signals"]
                or list(map(list, row["citations"])) != citations):
            raise ValueError("RAG reference differs from SRE evidence")
    scored = rag_report(refs, answers)
    return scored, dict(scope="RAG_SRE_REPLAY", total=24, submitted=scored["submitted"],
                        outcomes=scored["outcomes"], aligned_per_submission=scored["aligned_per_submission"],
                        answers_sha256=hashlib.sha256(raw).hexdigest(),
                        inference_performed=False, provider_identity_attested=False,
                        production_authorized=False)


def combine(data, advisory=None, rag=None, e25=None, rag_answers=None):
    cases = {r["input_sha256"]: r for r in data["rows"] if r["expected_checks"] and not r.get("sre_only")}
    if len(cases) != 24:
        raise ValueError("unexpected campaign")
    reports = {}
    if rag_answers is not None:
        if rag is not None:
            raise ValueError("ambiguous RAG input")
        rag, comparison = rag_comparison(cases, rag_answers)
        data = dict(data, rag_comparison=comparison)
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
    return dict(data, evaluations=reports, scenario_domains=scenario_domains())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("advisory", "rag", "e25", *SPECS):
        parser.add_argument("--"+name, type=argparse.FileType("r"))
    parser.add_argument("--rag-answers", type=argparse.FileType("rb"))
    args = parser.parse_args()
    batch = vars(args).pop("rag_answers")
    sources = {k: json.load(v, object_pairs_hook=unique) for k, v in vars(args).items() if v}
    if batch is not None:
        sources["rag_answers"] = batch.read(1024 * 1024 + 1)
    sha = os.environ["GITHUB_SHA"]
    campaigns, domains, extra, trials = {}, {}, {}, []
    for name in SPECS:
        if name in sources:
            data = sources.pop(name)
            campaigns.update(summary(name, data, sha))
            domains.update(domain_results(name, data, sha, trials))
            if name == "uncertainty":
                from gamma_quality_evidence import order_controls
                extra["guide_order"] = order_controls(data, sha)
    if trials:
        extra["response_trials"] = trials
    print(json.dumps(dict(combine(snapshot(sha), **sources), campaigns=campaigns, domain_results=domains, **extra), ensure_ascii=False))
