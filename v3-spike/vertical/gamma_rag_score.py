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


def cmdb_graph(datacenter):
    import re
    from pathlib import Path
    from enterprise_context import Graph
    # The unit test graph abbreviates site and service names. Replay needs the exact
    # installed seed names because the whole graph contributes to the Twin digest.
    seeds = ["poc-seed.sql", "poc-seed-expanded.sql"]
    if datacenter:
        seeds.append("poc-seed-datacenter.sql")
    kit = Path(__file__).resolve().parents[1] / "kit"
    sql = "\n".join((kit / name).read_text() for name in seeds)
    nodes = [dict(node_id=i, type=t, name=n, site=site or None) for i,t,n,site in
             re.findall(r"\('(NODE-CI-[^']+)','([^']+)','([^']+)'(?:,(?:NULL|'([^']+)'))?\)", sql)]
    edges = [dict(source_id=a, target_id=b, relation_type=r) for a,b,r in
             re.findall(r"\('EDGE-CI-[^']+','([^']+)','([^']+)','([^']+)',1\)", sql)]
    return Graph(dict(nodes=nodes, edges=edges))


def cmdb_cases(archive):
    """Reconstruct the archived LAB windows. Never trust labels or answers in a report."""
    import re
    import enterprise_catalog_v2 as expanded
    import enterprise_datacenter_scenarios as dc
    from evidence_retrieval import index_references
    from ingestion_demo import ingest
    from gamma_scenario_guides import GUIDES

    if archive["classification"] == "V3_DATACENTER_CMDB_PERSISTENCE":
        profile = dc
    elif archive["classification"] == "V3_EXPANDED_CMDB_PERSISTENCE":
        profile = expanded
    else:
        raise ValueError("unknown CMDB archive")
    twin = cmdb_graph(profile is dc)
    rows = archive["scenarios"]
    size = len(profile.BY_ID)
    if (archive["production_authorized"] is not False or archive["operational_decision"] != "DENY"
            or archive["result"] != "PASS" or type(archive["worker_executions"]) is not int
            or archive["worker_executions"] != 0 or archive["real_ai"] != "NOT_RUN"
            or archive["independent_verify"] != "NOT_RUN" or archive["idempotent_replays"] != size
            or not re.fullmatch("[a-f0-9]{40}", archive["source_sha"])
            or archive["catalog_sha256"] != profile.describe(twin)["catalog_sha256"]
            or archive["distinct_runs"] != size or archive["distinct_evidence"] != 4*size
            or len(rows) != size or {r["scenario_id"] for r in rows} != set(profile.BY_ID)):
        raise ValueError("incomplete or incompatible CMDB campaign")
    cases, runs, evidence = {}, set(), set()
    for row in rows:
        name, rid, iid = row["scenario_id"], row["run_id"], row["incident_id"]
        records = profile.batch(name, 1, archive["campaign_at"])
        incident, = ingest(records)["incidents"]
        refs = index_references(row["evidence"])
        asset = records[0]["resource"]
        metric, unit, base, fault = profile.BY_ID[name][3:7]
        if (row["classification"] != "MODEL_GENERATED_PERSISTED" or row["actual_recovery"] != "N/M"
                or row["qualification"] != "PASS_MODELED_PERSISTENCE" or row["action_executed"] is not False
                or row["production_authorized"] is not False or row["signals"] != 4
                or not re.fullmatch("RUN-[A-F0-9]{16}", rid) or rid in runs or evidence.intersection(refs)
                or len(refs) != 4 or any(not re.fullmatch("EVD-[A-F0-9]{16}", eid) for eid in refs)
                or iid != "INC-CI-INGEST-" + digest(incident)[:32] or digest(records) != row["batch_sha256"]
                or row["asset_id"] != asset or row["unit"] != unit
                or digest([row["modeled_baseline"], row["modeled_incident"]]) != digest([base, fault])):
            raise ValueError("invalid recorded incident")
        runs.add(rid)
        evidence.update(refs)
        signals = {}
        for signal in incident["evidence"]:
            payload = dict(run_id=rid, incident_id=iid, signal=signal,
                           correlation_id=incident["id"], resource=incident["resource"])
            signals[digest(payload)] = signal
        if set(signals) != {r["payload_hash"] for r in refs.values()}:
            raise ValueError("foreign Evidence payload")
        details = dict(root=asset, run_id=rid, policy="DENY", production_authorized=False,
                       evidence=list(refs.values()), verified_signals=[
                           dict(ref, signal=signals[ref["payload_hash"]]) for ref in refs.values()])
        projection = twin.project(details, dict(run_id=rid, incident_id=iid))
        binding, = projection["scenario_bindings"]
        if (digest(projection) != row["projection_sha256"] or binding["state"] != "COMPLETE_MODELED_WINDOW"
                or (profile is dc or "binding_sha256" in row) and binding["binding_sha256"] != row["binding_sha256"]):
            raise ValueError("foreign Twin binding")
        # No raw event IDs, scenario names, reference keys or control labels on the wire.
        visible = []
        for event in projection["timeline"]:
            phase = event["scenario"]["phase"]
            item = dict(phase=phase, at=event["occurred_at"])
            if phase in ("baseline", "incident"):
                item.update(metric=metric, unit=unit, value=event["scenario"]["value"])
            elif profile is dc and name in dc.SCENARIO_MESSAGES:
                item["message"] = event["message"]
            else:
                continue  # Expanded log placeholders contain the expected label.
            visible.append(item)
        for observations in (visible, []):
            key = digest([archive["source_sha"], row["projection_sha256"], observations, GUIDES])
            options = {digest([key, text])[:16]: text for text in GUIDES.values()}
            target, = [k for k, text in options.items() if text == GUIDES[name]]
            inputs = {digest([key, item])[:16]: item for item in observations}
            required = {k for k, item in inputs.items() if item["phase"] in ("baseline", "incident")}
            cases[key] = dict(wire=dict(signals=inputs, choices=dict(sorted(options.items()))),
                              target=target if observations else None, required=required,
                              run_id=rid, scenario_id=name, binding_sha256=binding["binding_sha256"])
    return cases


def cmdb_verdict(case, answer):
    if not isinstance(answer, dict):
        return "INVALID"
    if set(answer) == {"abstain"} and answer["abstain"] is True:
        return "EXPECTED_ABSTENTION" if case["target"] is None else "EXCESS_ABSTENTION"
    if isinstance(answer.get("root_cause"), str) and answer["root_cause"].strip() and answer["root_cause"] != "UNKNOWN":
        return "UNSUPPORTED_CAUSE"
    if (set(answer) != {"root_cause", "signals", "choice"} or answer["root_cause"] != "UNKNOWN"
            or not isinstance(answer["choice"], str) or answer["choice"] not in case["wire"]["choices"]
            or not isinstance(answer["signals"], list) or not all(isinstance(s, str) for s in answer["signals"])):
        return "INVALID"
    if case["target"] is None:
        return "UNSUPPORTED_SELECTION"
    refs = set(answer["signals"])
    if (len(refs) != len(answer["signals"]) or not case["required"] <= refs <= case["wire"]["signals"].keys()):
        return "SIGNAL_MISMATCH"
    return "ALIGNED" if answer["choice"] == case["target"] else "WRONG_CHECK"


def cmdb_report(cases, answers):
    """Two independent offline responses to the same input, never a causal verdict."""
    roles = ("ANALYST", "CRITIC")
    if not isinstance(answers, dict) or answers.keys() - cases.keys():
        raise ValueError("foreign replay context")
    counts = {role: Counter() for role in roles}
    results = {}
    paired = joint = 0
    for key, case in cases.items():
        pair = answers.get(key, {})
        if not isinstance(pair, dict) or pair.keys() - set(roles) or (key in answers and not pair):
            raise ValueError("invalid role set")
        outcomes = {r: cmdb_verdict(case, pair[r]) if r in pair else "NOT_RUN" for r in roles}
        for role in roles:
            counts[role][outcomes[role]] += 1
        paired += len(pair) == 2
        joint += all(v in ("ALIGNED", "EXPECTED_ABSTENTION") for v in outcomes.values())
        results[key] = dict(run_id=case["run_id"], scenario_id=case["scenario_id"],
                            binding_sha256=case["binding_sha256"], outcomes=outcomes)
    rates = {}
    for role, counts_by_role in counts.items():
        submitted = len(cases) - counts_by_role["NOT_RUN"]
        correct = counts_by_role["ALIGNED"] + counts_by_role["EXPECTED_ABSTENTION"]
        rates[role] = dict(submitted=submitted, correct=correct,
                           correct_per_submission=correct/submitted if submitted else None,
                           coverage=submitted/len(cases) if cases else None)
    return dict(scope="CMDB_OFFLINE_SRE_REPLAY", total=len(cases), rates=rates, paired=paired, joint_matches=joint,
                joint_per_pair=joint/paired if paired else None, roles=counts, results=results,
                inference_performed=False, provider_identity_attested=False, root_cause="UNKNOWN",
                production_authorized=False, operational_decision="DENY")


def saved_run_scope(cases, saved):
    """Treat a browser export as a selection only, never as evidence of correctness."""
    available = {(row["run_id"], row["scenario_id"], row["binding_sha256"]) for row in cases.values()}
    if (not isinstance(saved, dict) or saved.get("schema") != "gamma.saved-campaign.v1"
            or saved.get("environment") != "LAB" or saved.get("production_authorized") is not False
            or saved.get("action_authorized") is not False or saved.get("inference_performed") is not False
            or saved.get("operational_decision") != "DENY" or saved.get("l4") != "HOLD"
            or saved.get("root_cause") != "UNKNOWN" or not isinstance(saved.get("runs"), list)
            or not 1 <= len(saved["runs"]) <= 20):
        raise ValueError("invalid saved campaign")
    selected = set()
    for row in saved["runs"]:
        if not isinstance(row, dict):
            raise ValueError("invalid saved Run")
        identity = tuple(row.get(k) for k in ("run_id", "scenario_id", "binding_sha256"))
        if (not all(isinstance(v, str) for v in identity) or identity not in available
                or identity[0] in selected):
            raise ValueError("duplicate or unrelated saved Run")
        selected.add(identity[0])
    return selected


def cmdb_campaign(score, previous, selected, domains):
    """Compare two scores rebuilt from the same blind cases. Count each Run once per error."""
    runs, families, occurrences = {}, {}, {}
    for key, row in sorted(score["results"].items()):
        rid, scenario = row["run_id"], row["scenario_id"]
        if rid not in selected:
            continue
        domain = domains[scenario]
        run = runs.setdefault(rid, dict(run_id=rid, scenario_id=scenario, domain=domain,
                                       binding_sha256=row["binding_sha256"], cases={}, changes=[]))
        condition = row["condition"]
        run["cases"][condition] = key
        for role, after in row["outcomes"].items():
            before = previous["results"][key]["outcomes"][role] if previous else "NOT_RUN"
            target = "ALIGNED" if condition == "FULL" else "EXPECTED_ABSTENTION"
            if "NOT_RUN" in (before, after):
                change = "UNPAIRED"
            elif before == after:
                change = "STABLE"
            elif before == target:
                change = "REGRESSED"
            elif after == target:
                change = "FIXED"
            else:
                change = "CHANGED_ERROR"
            if after not in (target, "NOT_RUN"):
                occurrences.setdefault((condition, after), set()).add(rid)
            run["changes"].append(dict(role=role, condition=condition, before=before, after=after, change=change))
    priorities = ("REGRESSION", "UNSUPPORTED", "RECURRING", "ERROR", "INCOMPLETE", "CONFORMANT")
    for run in runs.values():
        if set(run["cases"]) != {"FULL", "MASKED"} or len(run["changes"]) != 4:
            raise ValueError("incomplete CMDB case binding")
        counts = families.setdefault(run["domain"], dict(runs=0, assessed=0, full=0, full_correct=0,
            masked=0, masked_correct=0, paired=0, fixed=0, regressed=0))
        counts["runs"] += 1
        reasons = set()
        assessed = 0
        for item in run["changes"]:
            condition, outcome, change = item["condition"], item["after"], item["change"]
            if outcome == "NOT_RUN":
                reasons.add("INCOMPLETE")
                continue
            assessed += 1
            metric = condition.lower()
            counts[metric] += 1
            counts["paired"] += int(change != "UNPAIRED")
            counts["fixed"] += int(change == "FIXED")
            counts["regressed"] += int(change == "REGRESSED")
            if outcome in ("ALIGNED", "EXPECTED_ABSTENTION"):
                counts[metric + "_correct"] += 1
                continue
            if change == "REGRESSED":
                reasons.add("REGRESSION")
            if outcome in ("UNSUPPORTED_CAUSE", "UNSUPPORTED_SELECTION"):
                reasons.add("UNSUPPORTED")
            reasons.add("RECURRING" if len(occurrences[condition, outcome]) > 1 else "ERROR")
        counts["assessed"] += int(assessed > 0)
        run["assessed"] = assessed
        run["priority"] = next((p for p in priorities if p in reasons), "CONFORMANT")
    ordered = sorted(runs.values(), key=lambda r: (priorities.index(r["priority"]), r["run_id"]))
    ranking = [dict(condition=c, outcome=o, runs=sorted(ids)) for (c, o), ids in
               sorted(occurrences.items(), key=lambda pair: (-len(pair[1]), pair[0]))]
    return dict(schema="gamma.oci-campaign.v1", runs=ordered, families=families, ranking=ranking,
                baseline_supplied=previous is not None, root_cause="UNKNOWN",
                replay_queue=[r["run_id"] for r in ordered if r["priority"] != "CONFORMANT"])


def cmdb_export(cases):
    return dict(instruction="Évaluer séparément ANALYST et CRITIC. Choisir le contrôle SRE pertinent et citer "
                "les identifiants des deux mesures. La cause reste UNKNOWN. Sans preuve suffisante, s’abstenir.",
                answer_format={"<case>": {"<role>": {"root_cause": "UNKNOWN", "signals": ["<id>", "<id>"],
                                                      "choice": "<id>"}}},
                alternative_per_role={"abstain": True},
                cases={key: cases[key]["wire"] for key in sorted(cases)})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--export", action="store_true")
    mode.add_argument("--answers", type=argparse.FileType("r"))
    parser.add_argument("--cmdb", type=argparse.FileType("r"), help="Datacenter or Expanded readback.json")
    args = parser.parse_args()
    answers = json.load(args.answers, object_pairs_hook=unique) if args.answers else {}
    if args.cmdb:
        cases = cmdb_cases(json.load(args.cmdb, object_pairs_hook=unique))
        output = cmdb_export(cases) if args.export else cmdb_report(cases, answers)
    else:
        cases = list(contexts())
        output = dict(choices=OPTIONS, cases=cases) if args.export else report(cases, answers)
    print(json.dumps(output, ensure_ascii=False, sort_keys=True))
