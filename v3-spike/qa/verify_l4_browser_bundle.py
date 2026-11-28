"""Offline cross-check of the measured GAMMA CI bundle; not a runtime qualification."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import zipfile

HEX = re.compile(r"[a-f0-9]{64}")
SHA = re.compile(r"[a-f0-9]{40}")
RUN = re.compile(r"RUN-[A-F0-9]{16}")
FILES = {f"l4-browser-{i}-{kind}.png" for i in range(2) for kind in ("timeline", "diagnosis")} | {"l4-browser-abstention.png"}
LIMIT = 16 * 1024 * 1024


def require(ok, message):
    if not ok:
        raise ValueError(message)


def match(pattern, value):
    return isinstance(value, str) and pattern.fullmatch(value) is not None


def verify(path, expected_digest, source_sha):
    require(match(HEX, expected_digest) and match(SHA, source_sha), "invalid expected identities")
    path = Path(path)
    require(path.stat().st_size <= LIMIT, "archive too large")
    with path.open("rb") as stream:
        require(hashlib.sha256(stream.read(LIMIT + 1)).hexdigest() == expected_digest, "archive digest mismatch")
        stream.seek(0)
        with zipfile.ZipFile(stream) as archive:
            entries = archive.infolist()
            names = [entry.filename for entry in entries]
            require(len(names) == len(set(names)), "duplicate archive member")
            require(sum(entry.file_size for entry in entries) <= LIMIT, "expanded archive too large")
            def read(name):
                require(name in names, "missing " + name)
                return archive.read(name)
            def receipt(name):
                value = json.loads(read(name))
                require(type(value) is dict and value.get("result") == "PASS" and value.get("production_authorized") is False, "invalid receipt " + name)
                return value
            browser = receipt("l4-measured-browser.json")
            measured = receipt("multiasset-observed.json")
            enterprise = receipt("enterprise-smoke.json")
            restore = receipt("poc-restore-post-e17-proof.json")
            require(browser["classification"] == "V3_L4_MEASURED_OPERATOR_BROWSER" and browser["read_only"] is True, "browser scope mismatch")
            require(measured["classification"] == "MULTIASSET_MEASURED_SYNTHETIC_LAB", "measurement scope mismatch")
            require(browser["source_sha"] == restore["source_sha"] == source_sha, "source mismatch")
            require(restore["source_snapshot_match"] == "PASS" and restore["source_unchanged"] is True, "restore mismatch")
            runs, episodes = browser["runs"], measured["incidents"]
            require(type(runs) is list and type(episodes) is list and len(runs) == len(episodes) == 2, "expected two measured runs")
            seen_runs, seen_incidents, seen_evidence = set(), set(), set()
            for run, episode in zip(runs, episodes):
                require(all(run[k] == episode[k] for k in ("run_id", "incident_id", "evidence_sha256", "rca_evidence_ids")), "browser/measurement mismatch")
                rid, iid, evidence = run["run_id"], run["incident_id"], run["evidence_sha256"]
                require(match(RUN, rid) and rid not in seen_runs and isinstance(iid, str) and iid not in seen_incidents, "duplicate or invalid incident identity")
                require(type(evidence) is dict and len(evidence) == 4 and all(match(HEX, h) for h in evidence.values()) and not seen_evidence.intersection(evidence), "invalid or shared Evidence")
                refs = run["rca_evidence_ids"]
                require(type(refs) is list and len(refs) == len(set(refs)) == 2 and set(refs) <= set(evidence), "invalid RCA references")
                require(run["policy"] == episode["operational_decision"] == "DENY" and run["simulation"] == episode["policy_decision"] == "SIMULATE" and episode["host_execution"] is False, "unsafe decision")
                require(episode["root_cause"] == "UNKNOWN" and episode["confidence"] is None and episode["replay_unchanged"] is True, "unsupported RCA or replay")
                seen_runs.add(rid); seen_incidents.add(iid); seen_evidence.update(evidence)
            abstention = browser["abstention_run_id"]
            require(match(RUN, abstention) and abstention == enterprise["individual_run_id"] and abstention not in seen_runs, "abstention mismatch")
            captures = browser["captures"]
            require(type(captures) is list and len(captures) == len(FILES) and {c["file"] for c in captures} == FILES, "capture set mismatch")
            for capture in captures:
                raw = read(capture["file"])
                require(raw.startswith(b"\x89PNG\r\n\x1a\n") and len(raw) > 1024 and len(raw) == capture["bytes"] and hashlib.sha256(raw).hexdigest() == capture["sha256"], "capture mismatch: " + capture["file"])
    return {"result": "PASS", "scope": "OFFLINE_BUNDLE_CONSISTENCY_ONLY", "source_sha": source_sha, "archive_sha256": expected_digest, "runs": sorted(seen_runs), "abstention_run_id": abstention, "captures": len(captures), "evidence": len(seen_evidence), "core_business_stages_qualified": restore.get("core_business_stages_qualified") is True, "production_authorized": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive")
    parser.add_argument("--archive-sha256", required=True)
    parser.add_argument("--source-sha", required=True)
    args = parser.parse_args()
    try:
        result = verify(args.archive, args.archive_sha256, args.source_sha)
    except (ValueError, KeyError, TypeError, OSError, zipfile.BadZipFile) as exc:
        print(json.dumps({"result": "FAIL", "reason": str(exc)}))
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
