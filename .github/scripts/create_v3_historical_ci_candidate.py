#!/usr/bin/env python3
"""Create an isolated merge candidate from two explicit, immutable Git commit SHAs.

This deliberately does not read GITHUB_SHA, a PR merge ref, or event JSON.
It never updates a branch. Missing objects and merge conflicts stop before
candidate creation, so downstream runtime jobs must depend on this step.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys


SHA_RE = re.compile(r"[0-9a-f]{40}")


class CandidateError(RuntimeError):
    pass


def git(*args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        ["git", *args], text=True, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, check=False,
    )
    if check and result.returncode:
        raise CandidateError(result.stderr.strip() or f"git {' '.join(args)} failed")
    return result


def exact_commit(value: str, label: str) -> str:
    if not SHA_RE.fullmatch(value):
        raise CandidateError(f"{label} must be a full 40-character lowercase SHA")
    result = git("rev-parse", "--verify", f"{value}^{{commit}}", check=False)
    if result.returncode:
        raise CandidateError(f"{label} object unavailable: {value}")
    resolved = result.stdout.strip()
    if resolved != value:
        raise CandidateError(f"{label} did not resolve to the requested exact SHA")
    return resolved


def create_candidate(base_sha: str, head_sha: str) -> dict[str, object]:
    base = exact_commit(base_sha, "base_sha")
    head = exact_commit(head_sha, "head_sha")

    # --write-tree returns non-zero on conflicts; do not create a commit then.
    merged = git("merge-tree", "--write-tree", base, head, check=False)
    if merged.returncode:
        raise CandidateError("merge-tree failed or conflicted; runtime planning forbidden")
    tree = merged.stdout.splitlines()[0].strip() if merged.stdout.splitlines() else ""
    if not SHA_RE.fullmatch(tree):
        raise CandidateError("merge-tree did not return a valid tree SHA")

    created = git(
        "-c", "user.name=AIOps CI candidate",
        "-c", "user.email=aiops-ci@users.noreply.github.com",
        "commit-tree", tree, "-p", base, "-p", head,
        "-m", f"CI historical candidate: {base[:12]} + {head[:12]}",
        check=False,
    )
    if created.returncode:
        raise CandidateError("could not create isolated candidate commit")
    candidate = created.stdout.strip()
    if not SHA_RE.fullmatch(candidate):
        raise CandidateError("git commit-tree returned an invalid candidate SHA")

    raw = git("cat-file", "-p", candidate).stdout.splitlines()
    parents = [line.split()[1] for line in raw if line.startswith("parent ")]
    if parents != [base, head]:
        raise CandidateError("candidate parent order differs from explicit base/head")
    return {
        "classification": "V3_HISTORICAL_CI_MERGE_CANDIDATE",
        "base_sha": base,
        "head_sha": head,
        "candidate_sha": candidate,
        "tree_sha": tree,
        "parents": parents,
        "runtime_planning": "ELIGIBLE_AFTER_CANDIDATE_VERIFICATION",
        "production_authorized": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-sha", required=True)
    parser.add_argument("--head-sha", required=True)
    args = parser.parse_args()
    try:
        receipt = create_candidate(args.base_sha, args.head_sha)
    except CandidateError as exc:
        print(json.dumps({
            "classification": "V3_HISTORICAL_CI_PREPARATION_BLOCKED",
            "reason": str(exc),
            "runtime_planning": "STOP",
            "production_authorized": False,
        }, sort_keys=True), file=sys.stderr)
        return 2
    print(json.dumps(receipt, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
