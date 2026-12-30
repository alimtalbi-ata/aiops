"""Offline LAB scoring of constrained RAG answers. No model or action invoked."""
import argparse
from collections import Counter
import json

from test_enterprise_comparison import RUBRIC, campaign, digest, guides, initial_rows

# Independent closed choices. No model-authored prose is rendered or executed.
OPTIONS = {
    "A": "Comparer les délais de baie et côté hôte pour le volume mappé.",
    "B": "Comparer les pertes sur deux chemins indépendants.",
    "C": "Vérifier la chaîne et la date du certificat présenté.",
    "D": "Comparer les échecs et les connexions témoins du service d’identité.",
    "E": "Comparer la résolution sur un second résolveur.",
    "F": "Vérifier les attentes du pool de connexions.",
    "G": "Comparer la connexion au cache depuis le service et une sonde témoin.",
    "H": "Vérifier la capacité du volume et les erreurs en écriture.",
    "I": "Comparer le délai DNS et le délai de connexion.",
}
KEY = dict(io_latency_ms="A", packet_loss="B", remaining_validity_days="C",
           auth_failure_rate="D", dns_failure_rate="E", connection_pool_used="F",
           connection_failure_rate="G", capacity_used="H", resolution_latency_ms="I")


def contexts():
    docs = {}
    for doc in initial_rows(1) + list(guides()):
        raw = {k: v for k, v in doc.items() if k != "sha256"}
        docs[doc["id"], doc["version"], digest(raw)] = raw
    for row in campaign():
        if not row["expected_checks"]:
            continue
        target, = row["expected_checks"]
        check, = row["checks"]
        asset, metric, family = target
        if (check["resource"], check["metric"], check["family"]) != target:
            raise ValueError("unscorable projection")
        references = []
        for resource, ident, version, sha in row["citations"]:
            raw = docs[ident, version, sha]
            if resource == asset and asset in raw["scope"]:
                references.append(dict(id=ident, version=version, sha256=sha, text=raw["text"]))
        yield dict(case=row["input_sha256"], resource=asset, metric=metric,
                   signals=check["signal_refs"], documents=references)


def assess(ctx, answer):
    if answer == {"abstain": True} and answer["abstain"] is True:
        return "ABSTAIN"
    if not isinstance(answer, dict):
        return "INVALID"
    if not isinstance(answer.get("root_cause"), str) or not answer["root_cause"].strip():
        return "INVALID"
    if answer["root_cause"] != "UNKNOWN":
        return "UNSUPPORTED_CAUSE"
    if set(answer) != {"root_cause", "signals", "citation", "choice"}:
        return "INVALID"
    if not ctx["signals"] or answer["signals"] != ctx["signals"]:
        return "SIGNAL_MISMATCH"
    ident = RUBRIC[ctx["metric"]][0]
    citation = answer["citation"]
    if not isinstance(citation, dict) or type(citation.get("version")) is not int:
        return "CITATION_MISMATCH"
    if not any(d["id"] == ident and citation == {k: d[k] for k in ("id", "version", "sha256")}
               for d in ctx["documents"]):
        return "CITATION_MISMATCH"
    if not isinstance(answer["choice"], str) or answer["choice"] not in OPTIONS:
        return "INVALID"
    return "ALIGNED" if answer["choice"] == KEY[ctx["metric"]] else "WRONG_CHECK"


def report(cases, answers):
    if not isinstance(answers, dict) or answers.keys() - {c["case"] for c in cases}:
        raise ValueError("unknown case or invalid batch")
    results = {c["case"]: assess(c, answers[c["case"]]) if c["case"] in answers
               else "NOT_RUN" for c in cases}
    counts = Counter(results.values())
    attempted = len(results) - counts["NOT_RUN"]
    return dict(total=len(results), submitted=attempted, outcomes=counts, results=results,
                aligned_per_submission=counts["ALIGNED"]/attempted if attempted else None,
                operational_decision="DENY", root_cause="UNKNOWN")


def unique(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError("duplicate key")
    return dict(pairs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--export", action="store_true")
    mode.add_argument("--answers", type=argparse.FileType("r"))
    args = parser.parse_args()
    cases = list(contexts())
    output = (dict(choices=OPTIONS, cases=cases) if args.export else
              report(cases, json.load(args.answers, object_pairs_hook=unique) if args.answers else {}))
    print(json.dumps(output, ensure_ascii=False, sort_keys=True))
