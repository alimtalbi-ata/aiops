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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--live-lab", action="store_true")
    args = parser.parse_args()
    if not args.live_lab or not enabled(os.environ):
        parser.error("explicit LAB mode and shared Qwen profile required")
    sha = os.environ.get("GITHUB_SHA", "")
    if not re.fullmatch("[0-9a-f]{40}", sha):
        parser.error("set GITHUB_SHA to the dashboard source revision")
    sys.path.insert(0, str(args.candidate.resolve()))
    import rag_model_advisory as rag
    from dgx_fallback_router import DGXFallbackRouter, lab_pair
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
