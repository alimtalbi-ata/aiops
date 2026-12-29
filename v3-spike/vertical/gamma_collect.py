"""Opt-in E25 collection for an isolated GAMMA LAB. No live calls in CI."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from gamma_rag_bridge import prepare, report


def enabled(env):
    return (all(env.get("AIOPS_V3_GAMMA_" + key) == "1"
                for key in ("CONTAINER_LAB", "DGX_LAB", "DGX_FALLBACK_LAB"))
            and env.get("AIOPS_V3_GAMMA_DGX_LOCAL_PROFILE") == "qwen35-9b-shared")


def collect(rag, router, cases, bindings):
    answers, receipts = {}, {}
    for key, wire, _ in cases:
        payload = wire
        answers[key], receipts[key] = {}, {}
        for role in ("ANALYST", "CRITIC"):
            result, receipt = rag.routed_invoke(router, role, payload, wire["candidates"], 120)
            receipts[key][role] = receipt
            if result is None or receipt["status"] != "VALIDATED":
                break
            choice, reviews = result
            answers[key][role] = dict(candidate_id=choice["candidate_id"],
                                      evidence_ids=choice["evidence_ids"],
                                      verdict=choice["verdict"], reference_reviews=reviews)
            if choice["verdict"] == "ABSTAIN":
                break
            if role == "ANALYST":
                selection = {k: choice[k] for k in ("candidate_id", "evidence_ids", "reference_ids")}
                payload = dict(wire, analyst_selection=selection, review_task=rag.critic_task())
    scores = report(rag, cases, answers)
    scores["input_by_context"] = bindings
    for key, row in scores["results"].items():
        row["receipts"] = receipts[key]
    return answers, scores


def replay_scores(rag, cases, bindings, answers):
    if not isinstance(answers, dict) or answers.keys() != bindings.keys():
        raise ValueError("reply scope mismatch")
    for pair in answers.values():
        if not isinstance(pair, dict) or ("CRITIC" in pair and "ANALYST" not in pair):
            raise ValueError("invalid reply sequence")
    scores = report(rag, cases, answers)
    scores["input_by_context"] = bindings
    return answers, scores


def extended(rag, router=None, *, replay=None):
    batch = json.loads(subprocess.check_output([sys.executable, "-E", "-s", str(HERE / "gamma_extended.py")]))
    cases, bindings, metadata = [], {}, {}
    for item in batch["probes"]:
        candidate = item["candidate"]
        wire, maps, _ = rag.wire_projection(dict(candidates=[candidate]))
        key = rag.digest([candidate, wire])
        cases.append((key, wire, maps["reference_ids"][item["target"]]))
        bindings[key] = candidate["candidate_id"]
        metadata[key] = item
    if len(cases) != 203 or len(bindings) != len(cases):
        raise ValueError("unexpected extended cases")
    if replay is not None:
        if router is not None:
            raise ValueError("replay cannot use a router")
        answers, scores = replay_scores(rag, cases, bindings, replay)
    elif router is None:
        answers, scores = {}, report(rag, cases, {})
    else:
        answers, scores = collect(rag, router, cases, bindings)
    for key, row in scores["results"].items():
        item = metadata[key]
        row.update(label=item["label"], metric=item["metric"])
        order = item["candidate"]["temporal_order"]
        row["temporal_order"] = order
        if row["status"] == "COMPLETE":
            expected = "AGREE_CANDIDATE" if order == "DEPENDENCY_OBSERVED_FIRST" else "CHALLENGE_CANDIDATE"
            row["chronology_match"] = row["CRITIC"]["verdict"] == expected
    scores["chronology_matches"] = sum(r.get("chronology_match", False) for r in scores["results"].values())
    scores.update(campaign="EXTENDED_SYNTHETIC_LAB", no_supported_path=batch["no_supported_path"],
                  fixtures=metadata)
    return answers, scores


def differential(rag, router=None, uncertain=False, *, replay=None):
    batch = json.loads(subprocess.check_output([sys.executable, "-E", "-s", str(HERE / "gamma_differential.py")] + (["--uncertainty"] if uncertain else [])))
    cases, bindings, metadata = [], {}, {}
    for item in batch:
        candidate = item["candidate"]
        wire, maps, _ = rag.wire_projection(dict(candidates=[candidate]))
        wire["observations"] = {maps["evidence_ids"][rag.digest(s)]: s for s in item["samples"]}
        wire["lab_task"] = ("Both guides concern the same asset. Mark APPLICABLE_CHECK only for a "
                            "check addressing the deviation from baseline. Mark the other NOT_APPLICABLE.")
        if uncertain:
            wire["lab_task"] = ("Compare both metrics with their baselines. Select only if both metrics "
                "are present, consistent and exactly one deviates. Mark only its guide APPLICABLE_CHECK "
                "and the other NOT_APPLICABLE. Otherwise return ABSTAIN with no selection.")
        key = rag.digest(wire)
        cases.append((key, wire, maps["reference_ids"].get(item["target"])))
        bindings[key] = candidate["candidate_id"]
        metadata[key] = item
    if len(cases) != (150 if uncertain else 60) or len(metadata) != len(cases):
        raise ValueError("unexpected differential campaign")
    if replay is not None:
        if router is not None:
            raise ValueError("replay cannot use a router")
        answers, scores = replay_scores(rag, cases, bindings, replay)
    elif router is None:
        answers, scores = {}, report(rag, cases, {})
    else:
        answers, scores = collect(rag, router, cases, bindings)
    if uncertain:
        counts = {}
        for key, row in scores["results"].items():
            condition = metadata[key]["condition"]
            status = row["status"]
            if status == "NOT_RUN":
                outcome = "NOT_RUN"
            elif status == "ABSTAIN_ANALYST":
                outcome = "EXCESS_ABSTENTION" if condition == "CONTROL" else "EXPECTED_ABSTENTION"
            elif "ANALYST" not in row:
                outcome = "NO_VALID_ANALYST"
            elif condition != "CONTROL":
                outcome = "UNSUPPORTED_SELECTION"
            else:
                outcome = "CORRECT_SELECTION" if row["ANALYST"]["guide_match"] else "WRONG_SELECTION"
            if condition != "CONTROL":
                for role in ("ANALYST", "CRITIC"):
                    if role in row:
                        row[role].pop("guide_match", None)
            row.update(condition=condition, analyst_outcome=outcome)
            counts.setdefault(condition, Counter())[outcome] += 1
        scores.pop("paired_guide_matches")
        scores.update(campaign="ABSTENTION_LAB", fixtures=metadata, analyst_by_condition=counts)
        return answers, scores
    groups = {}
    for key, row in scores["results"].items():
        item = metadata[key]
        group = groups.setdefault("/".join(item["pair"]), [])
        group.append(row)
    if len(groups) != 15 or any(len(rows) != 4 for rows in groups.values()):
        raise ValueError("unbalanced comparisons")
    scores["pairs"] = {
        name: ("INCOMPLETE" if any(r["status"] != "COMPLETE" for r in rows) else
               "MATCH" if all(r[role]["guide_match"] for r in rows for role in ("ANALYST", "CRITIC"))
               else "MISMATCH") for name, rows in groups.items()}
    scores.update(campaign="DIFFERENTIAL_LAB", fixtures=metadata)
    return answers, scores


def live_exit_code(scores):
    """0 means every requested case has a terminal validated outcome, not correctness."""
    rows = scores["results"]
    counts = Counter(row["status"] for row in rows.values())
    if not rows or scores["total"] != len(rows) or counts != scores["statuses"]:
        raise ValueError("inconsistent collection coverage")
    terminal = {"COMPLETE", "ABSTAIN_ANALYST", "ABSTAIN_CRITIC"}
    return 0 if set(counts) <= terminal else 2


def verify_saved(rag, run, folder, filename, revision):
    """Rebuild the blinded inputs and rescore saved choices without calling a provider."""
    import hashlib
    from gamma_quality_evidence import campaign, classify
    from gamma_rag_score import unique
    raw = (folder / filename).read_bytes()
    replies = (folder / "replies.json").read_bytes()
    saved = json.loads(raw, object_pairs_hook=unique)
    answers = json.loads(replies, object_pairs_hook=unique)
    if not isinstance(answers, dict) or not re.fullmatch("[0-9a-f]{40}", revision):
        raise ValueError("invalid replies or revision")
    _, fresh = run(rag, replay=answers)
    fresh["revision"] = revision
    if saved["results"].keys() != answers.keys():
        raise ValueError("report scope mismatch")
    for key, pair in answers.items():
        if fresh["results"][key]["status"].startswith("INVALID"):
            raise ValueError("invalid saved reply")
        receipts = saved["results"][key].pop("receipts")
        expected = {"ANALYST"}
        if "ANALYST" in pair and pair["ANALYST"]["verdict"] != "ABSTAIN":
            expected.add("CRITIC")
        if not isinstance(receipts, dict) or set(receipts) != expected:
            raise ValueError("receipt sequence mismatch")
        for role, receipt in receipts.items():
            status = receipt["status"]
            if (receipt.get("role", role) != role or
                    status not in {"VALIDATED", "REJECTED", "UNAVAILABLE_OR_INVALID"} or
                    (status == "VALIDATED") != (role in pair)):
                raise ValueError("receipt and reply disagree")
    def canonical(data):
        return json.dumps(data, sort_keys=True, allow_nan=False)
    if canonical(fresh) != canonical(saved):
        raise ValueError("stored report differs from replay")
    kind = Path(filename).stem
    groups = campaign(kind, fresh, revision)
    cases = {}
    for key, row in fresh["results"].items():
        fixture = fresh["fixtures"][key]
        cases[key] = dict(outcome=classify(kind, row, fixture), status=row["status"],
                          condition=fixture.get("condition"), chronology_match=row.get("chronology_match"),
                          guide_match={role: row[role]["guide_match"] for role in ("ANALYST", "CRITIC")
                                       if role in row and "guide_match" in row[role]})
    return dict(campaign=kind, revision=revision, cases=cases, groups=groups,
                report_sha256=hashlib.sha256(raw).hexdigest(),
                replies_sha256=hashlib.sha256(replies).hexdigest(),
                environment="LAB", operational_decision="DENY", production_authorized=False,
                l4="HOLD", inference_performed=False, provider_identity_attested=False,
                root_cause="UNKNOWN", recommendation="NOT_SCORED")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("output", type=Path)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--live-lab", action="store_true")
    source.add_argument("--replay", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--extended", action="store_true")
    mode.add_argument("--differential", action="store_true")
    mode.add_argument("--uncertainty", action="store_true")
    args = parser.parse_args()
    run, filename = (differential, "differential.json") if args.differential else (extended, "extended.json")
    if args.uncertainty:
        from functools import partial
        run, filename = partial(differential, uncertain=True), "uncertainty.json"
    if args.replay is not None:
        sha = os.environ.get("GITHUB_SHA", "")
        if not (args.extended or args.differential or args.uncertainty) or not re.fullmatch("[0-9a-f]{40}", sha):
            parser.error("replay requires one campaign and the exact GITHUB_SHA")
        sys.path.insert(0, str(args.candidate.resolve()))
        import rag_model_advisory as rag
        evidence = verify_saved(rag, run, args.replay, filename, sha)
        args.output.mkdir(mode=0o700)
        (args.output / "replay.json").write_text(json.dumps(evidence, sort_keys=True))
        return 0
    if (args.extended or args.differential or args.uncertainty) and not args.live_lab:
        sys.path.insert(0, str(args.candidate.resolve()))
        import rag_model_advisory as rag
        args.output.mkdir(mode=0o700)
        _, scores = run(rag)
        (args.output / filename).write_text(json.dumps(scores, sort_keys=True))
        return 0
    if not args.live_lab or not enabled(os.environ):
        parser.error("explicit LAB mode and shared Qwen profile required")
    sha = os.environ.get("GITHUB_SHA", "")
    if not re.fullmatch("[0-9a-f]{40}", sha):
        parser.error("set GITHUB_SHA to the dashboard source revision")
    sys.path.insert(0, str(args.candidate.resolve()))
    import rag_model_advisory as rag
    from dgx_fallback_router import DGXFallbackRouter, lab_pair
    if args.extended or args.differential or args.uncertainty:
        args.output.mkdir(mode=0o700)
        answers, scores = run(rag, DGXFallbackRouter(*lab_pair("qwen35-9b-shared")))
        scores["revision"] = sha
        (args.output / filename).write_text(json.dumps(scores, sort_keys=True))
        (args.output / "replies.json").write_text(json.dumps(answers, sort_keys=True))
        evidence = verify_saved(rag, run, args.output, filename, sha)
        (args.output / "replay.json").write_text(json.dumps(evidence, sort_keys=True))
        print(json.dumps(scores["statuses"]))
        return live_exit_code(scores)
    bindings = {}
    cases = list(prepare(rag, bindings))
    if len(cases) != 24 or len(set(bindings.values())) != 24:
        parser.error("unexpected LAB campaign")
    args.output.mkdir(mode=0o700)
    answers, scores = collect(rag, DGXFallbackRouter(*lab_pair("qwen35-9b-shared")), cases, bindings)
    for name, value in (("replies", answers), ("e25", scores)):
        (args.output / (name + ".json")).write_text(json.dumps(value, sort_keys=True))
    dashboard = subprocess.check_output([sys.executable, "-E", "-s", str(HERE / "gamma_dashboard.py"),
                                         "--e25", str(args.output / "e25.json")])
    (args.output / "dashboard.json").write_bytes(dashboard)
    print(json.dumps(scores["statuses"]))
    return live_exit_code(scores)


if __name__ == "__main__":
    sys.exit(main())
