"""Reject a stale PR merge checkout before expensive LAB qualification."""
import json
import os
import re
import subprocess
from pathlib import Path


def verify(env, commit, event):
    sha = env["GITHUB_SHA"]
    lines = commit.split("\n\n", 1)[0].splitlines()
    parents = [line.split()[1] for line in lines if line.startswith("parent ")]
    if not re.fullmatch(r"[a-f0-9]{40}", sha):
        raise ValueError("invalid checkout SHA")
    if env.get("GITHUB_EVENT_NAME") == "pull_request":
        pr = event["pull_request"]
        expected = [pr["base"]["sha"], pr["head"]["sha"]]
        if parents != expected or any(not re.fullmatch(r"[a-f0-9]{40}", p) for p in expected):
            raise ValueError("PR checkout parents differ from event base and head")
    return {"classification": "V3_CI_CHECKOUT_BINDING", "source_sha": sha,
            "parents": parents, "event": env.get("GITHUB_EVENT_NAME"),
            "production_authorized": False}


def main():
    actual = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    if actual != os.environ["GITHUB_SHA"]:
        raise ValueError("checkout differs from GITHUB_SHA")
    commit = subprocess.check_output(["git", "cat-file", "-p", actual], text=True)
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text())
    print(json.dumps(verify(os.environ, commit, event), sort_keys=True))


if __name__ == "__main__":
    main()
