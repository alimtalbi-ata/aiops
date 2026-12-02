"""Qualify the existing E32 pre-action review against pinned real CPU models.

This is a disposable proxy LAB test, not a Core/Evidence, Worker or Learn test.
The production module owns the clock and its 60-second limit; never extend it.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import time

from dependency_component_archive import digest, require
from dependency_preaction import PreactionOwner, MAX_AGE_NS
from dependency_preaction_review import review
from lab_service_dependency_fixtures import DependencyFixture, KINDS
from model_attestation import SPECS, attest

DENIED = ("persisted_evidence", "causality_established", "action_authorized",
          "worker_action_verified", "learn_eligible", "production_authorized")


def qualify(ports, report_path):
    require(os.environ.get("GITHUB_ACTIONS") == "true"
            and os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted",
            "disposable hosted LAB required")
    sha = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    require(sha == os.environ.get("GITHUB_SHA"), "source mismatch")
    require(len(ports) == 2 and len(set(ports)) == 2
            and all(type(p) is int and 1024 <= p <= 65535
                    and p not in (7770, 7777, 7790) for p in ports),
            "distinct local model endpoints required")
    require(MAX_AGE_NS == 60_000_000_000, "unexpected freshness contract")
    providers = [{"endpoint": f"http://127.0.0.1:{port}/v1/chat/completions",
                  "model": spec[0]} for port, spec in zip(ports, SPECS)]
    report = {"classification": "V3_E32_REAL_PREACTION_PROXY_REVIEW",
              "source_sha": sha, "freshness_limit_ns": MAX_AGE_NS,
              "model_attestations": [], "cases": [], "result": "INCOMPLETE",
              "worker_executions": 0, "policy_admissions": 0,
              "learn_eligible": False, "production_authorized": False,
              "persisted_evidence": False}
    path = Path(report_path)
    def save():
        temp = path.with_suffix(".tmp")
        temp.write_text(json.dumps(report, sort_keys=True, indent=2) + "\n")
        temp.replace(path)
    save()
    for port, spec in zip(ports, SPECS):
        report["model_attestations"].append(attest(port, *spec))
        save()

    # Each repetition owns a newly created target and observation. No retries
    # or substitutions of a stale observation, no recovery action.
    for repetition in (1, 2):
        for kind in KINDS:
            case = {"incident_type": kind, "repetition": repetition,
                    "result": "INCOMPLETE", "review": None}
            report["cases"].append(case)
            save()
            with DependencyFixture(kind) as target:
                owner = PreactionOwner(target)
                target.inject()
                start = time.monotonic_ns()
                receipt = owner.observe()
                case["observation"] = receipt
                case["target_id"] = target.target_id
                save()
                try:
                    result = review(owner, receipt, *providers)
                except ValueError as exc:
                    case["result"] = ("EXPIRED_REJECTED" if str(exc) == "expired observation"
                                      else "REVIEW_REJECTED")
                    case["error"] = str(exc)
                else:
                    require(result["target_id"] == target.target_id
                            and result["observation_sha256"] == receipt["observation_sha256"]
                            and result["review_sha256"] == digest({
                                k: v for k, v in result.items() if k != "review_sha256"
                            }), "review binding mismatch")
                    require(result["root_cause"] == "UNKNOWN"
                            and result["operational_decision"] == "DENY"
                            and all(result[k] is False for k in DENIED),
                            "unexpected advisory authority")
                    invocations = result["invocations"]
                    require([v["role"] for v in invocations] in
                            (["ANALYST"], ["ANALYST", "CRITIC"])
                            and all(v["model"] == SPECS[i][0]
                                    and v["prompt_version"] == "E32_V1"
                                    and v["request_count"] == 1 and v["retry_count"] == 0
                                    for i, v in enumerate(invocations)),
                            "unexpected model receipt")
                    case["review"] = result
                    case["result"] = ("VALIDATED_PAIR" if len(invocations) == 2
                                      and all(v["status"] == "VALIDATED" for v in invocations)
                                      else "INCOMPLETE_MODEL_REVIEW")
                case["elapsed_ns_including_observe"] = time.monotonic_ns() - start
                require(target.attempts == 0 and target.state == "FAULT",
                        "unexpected intervention")
                case["controller_restorations"] = target.attempts
                save()
    require(len({c["target_id"] for c in report["cases"]}) == 4,
            "duplicate target identity")
    complete = sum(c["result"] == "VALIDATED_PAIR" for c in report["cases"])
    report["validated_pairs"] = complete
    report["result"] = ("PASS_ADVISORY_ONLY" if complete == 4
                        else "INCOMPLETE_FRESH_MODEL_REVIEW")
    save()
    return complete == 4


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--analyst-port", required=True, type=int)
    parser.add_argument("--critic-port", required=True, type=int)
    parser.add_argument("--report", required=True)
    args = parser.parse_args()
    raise SystemExit(0 if qualify((args.analyst_port, args.critic_port), args.report) else 1)
