"""Opt-in E25 collection for an isolated GAMMA LAB. No live calls in CI."""
import argparse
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


def extended(rag, router=None):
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
    if router is None:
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


def differential(rag, router=None):
    batch = json.loads(subprocess.check_output([sys.executable, "-E", "-s", str(HERE / "gamma_differential.py")]))
    cases, bindings, metadata = [], {}, {}
    for item in batch:
        candidate = item["candidate"]
        wire, maps, _ = rag.wire_projection(dict(candidates=[candidate]))
        wire["observations"] = {maps["evidence_ids"][rag.digest(s)]: s for s in item["samples"]}
        wire["lab_task"] = ("Both guides concern the same asset. Mark APPLICABLE_CHECK only for a "
                            "check addressing the deviation from baseline. Mark the other NOT_APPLICABLE.")
        key = rag.digest(wire)
        cases.append((key, wire, maps["reference_ids"][item["target"]]))
        bindings[key] = candidate["candidate_id"]
        metadata[key] = item
    if len(cases) != 60 or len(metadata) != 60:
        raise ValueError("unexpected differential campaign")
    if router is None:
        answers, scores = {}, report(rag, cases, {})
    else:
        answers, scores = collect(rag, router, cases, bindings)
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--live-lab", action="store_true")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--extended", action="store_true")
    mode.add_argument("--differential", action="store_true")
    args = parser.parse_args()
    run, filename = (differential, "differential.json") if args.differential else (extended, "extended.json")
    if (args.extended or args.differential) and not args.live_lab:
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
    if args.extended or args.differential:
        args.output.mkdir(mode=0o700)
        answers, scores = run(rag, DGXFallbackRouter(*lab_pair("qwen35-9b-shared")))
        scores["revision"] = sha
        (args.output / filename).write_text(json.dumps(scores, sort_keys=True))
        (args.output / "replies.json").write_text(json.dumps(answers, sort_keys=True))
        print(json.dumps(scores["statuses"]))
        return 0 if scores["complete"] else 2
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
    if scores["complete"] == 0:
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
