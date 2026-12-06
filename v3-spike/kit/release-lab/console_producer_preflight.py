"""Read-only availability check before a disposable cold-receiver daemon.

This is not a signature, archive, runtime, or business qualification.
The independently pinned receiver tuple remains mandatory.
"""
import argparse
import datetime
import json
import os
import re
import sys
import urllib.request


def validate(run, listing, *, run_id, source_sha, profile, repository, now):
    if profile not in ("technical", "enterprise"):
        raise ValueError("profile")
    if (str(run["id"]) != run_id or run["head_sha"] != source_sha
            or run["conclusion"] != "success" or run["status"] != "completed"
            or run["event"] != "push"
            or run["path"] != ".github/workflows/v3-console-release.yml"
            or run["head_repository"]["full_name"] != repository):
        raise ValueError("producer identity")
    prefix = "v3-enterprise-console-release-" if profile == "enterprise" else "v3-console-release-"
    names = {prefix + "signed-producer", prefix + "oci-content"}
    all_rows = listing["artifacts"]
    if listing["total_count"] != len(all_rows) or len(all_rows) > 100:
        raise ValueError("incomplete artifact inventory")
    rows = [a for a in all_rows if a["name"] in names]
    if len(rows) != 2 or {a["name"] for a in rows} != names:
        raise ValueError("missing or duplicate artifacts")
    result = []
    for row in sorted(rows, key=lambda a: a["name"]):
        expiration = datetime.datetime.fromisoformat(row["expires_at"].replace("Z", "+00:00"))
        if (row["expired"] is not False or type(row["id"]) is not int or row["id"] <= 0
                or type(row["size_in_bytes"]) is not int or row["size_in_bytes"] <= 0
                or not re.fullmatch(r"sha256:[a-f0-9]{64}", row["digest"])
                or expiration <= now):
            raise ValueError("unavailable artifact")
        result.append({k: row[k] for k in ("id", "name", "digest", "size_in_bytes", "expires_at")})
    if len({a["id"] for a in result}) != 2:
        raise ValueError("duplicate identity")
    return {"classification": "OCI_PRODUCER_METADATA_PREFLIGHT_ONLY",
            "source_sha": source_sha, "producer_run": int(run_id), "profile": profile,
            "artifacts": result, "archive_bytes_verified": False,
            "signature_verified": False, "runtime_qualified": False,
            "production_authorized": False}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--source-sha", required=True)
    parser.add_argument("--profile", choices=("enterprise", "technical"), required=True)
    args = parser.parse_args()
    try:
        if not re.fullmatch(r"[1-9][0-9]{0,19}", args.run_id) or not re.fullmatch(r"[a-f0-9]{40}", args.source_sha):
            raise ValueError("invalid pinned identity")
        repository = os.environ["GITHUB_REPOSITORY"]
        base = os.environ["GITHUB_API_URL"].rstrip("/")
        token = os.environ["GH_TOKEN"]
        if base != "https://api.github.com" or not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
            raise ValueError("API scope")
        def read(path):
            req = urllib.request.Request(base + "/repos/" + repository + path,
                headers={"Authorization": "Bearer " + token, "Accept": "application/vnd.github+json"})
            with urllib.request.urlopen(req, timeout=30) as response:
                return json.load(response)
        path = "/actions/runs/" + args.run_id
        result = validate(read(path), read(path + "/artifacts?per_page=100"),
                          run_id=args.run_id, source_sha=args.source_sha, profile=args.profile,
                          repository=repository, now=datetime.datetime.now(datetime.timezone.utc))
    except Exception:
        sys.exit("OCI_PRODUCER_ARTIFACTS_UNAVAILABLE_OR_UNVERIFIED")
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
