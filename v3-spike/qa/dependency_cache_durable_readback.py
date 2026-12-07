"""Reopen the completed E32 owner journal without the fixture or a network."""
import json
import os
from pathlib import Path
import sqlite3
import stat
import sys

from dependency_cache_owner_attempts import CacheOwnerAttempts
from dependency_cache_policy_driver import CACHE_RESOURCE
from dependency_component_archive import digest, require
from worker.v3_autonomous_contract import match

IDENTITY = ("run_id", "incident_id", "review_id")
DB = "independent-cache-attempt.db"


def durable_owner_readback(joined, database, source_sha):
    require(type(joined) is dict and joined.get("classification") == "E32_CACHE_RECIPE_RECEIPTS_JOINED_ONLY"
            and joined.get("source_sha") == source_sha and match(source_sha,r"[a-f0-9]{40}")
            and joined.get("resource") == CACHE_RESOURCE
            and joined.get("component_verdict") in ("RECOVERED","NOT_RECOVERED")
            and all(joined.get(k) is False for k in ("production_authorized","learn_eligible",
                "canonical_evidence_qualified","signed_installation_qualified"))
            and match(joined.get("admission_id"),r"LAB-[a-f0-9]{32}")
            and all(match(joined.get(k),r"[a-f0-9]{64}") for k in (
                "action_sha256","policy_readback_sha256","temporal_history_sha256","verify_record_sha256",
                "plan_sha256")), "foreign joined receipt")
    path = Path(database)
    require(path.is_absolute() and path.name == DB and path.resolve() == path,
            "private owner journal path required")
    info = path.parent.stat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid()
            and stat.S_IMODE(info.st_mode) == 0o700, "private owner journal directory required")
    attempt = CacheOwnerAttempts(path)
    admission = joined["admission_id"]
    action = attempt.read_completed(admission)
    saved = attempt.read_verify(admission)
    binding = action["binding"]
    verify = saved["record"]["verification"]
    require(digest(action) == joined["action_sha256"]
            and action["policy_readback_sha256"] == joined["policy_readback_sha256"]
            and binding["lab_action"]["resource"] == CACHE_RESOURCE
            and binding["plan_sha256"] == joined["plan_sha256"]
            and all(binding[k] == verify[k] == joined.get(k) for k in IDENTITY)
            and binding["lab_action"]["target_id"] == verify["target_id"] == joined.get("target_id")
            and saved["record_sha256"] == joined["verify_record_sha256"]
            and verify["action_receipt_sha256"] == joined["action_sha256"]
            and verify["component_verdict"] == joined["component_verdict"],
            "persisted owner records disagree with joined receipt")
    successes = {key:verify["measurements"][key]["successes"] for key in ("baseline","incident","after")}
    require(successes == joined.get("probe_successes")
            and all(type(joined["probe_successes"][k]) is int for k in successes),
            "stored probes disagree with joined receipt")
    return {"classification":"E32_OWNER_SQLITE_REOPEN_READ_ONLY",
            **{k:joined[k] for k in (*IDENTITY,"source_sha","target_id","admission_id","action_sha256",
                                    "verify_record_sha256","component_verdict")},
            "joined_receipt_sha256":digest(joined),"probe_successes":successes,
            "new_probes":0,"new_inferences":0,"new_actions":0,
            "policy_store_reopened":False,"service_restart_qualified":False,
            "signed_installation_qualified":False,"production_authorized":False,"learn_eligible":False}


def main():
    try:
        require(len(sys.argv)==1 and os.environ.get("AIOPS_V3_E32_DURABLE_READER")=="1",
                "explicit durable reader profile required")
        source = os.environ.get("V3_CLIENT_SOURCE_SHA")
        require(Path("/lab/source-sha").read_text().strip()==source, "foreign receiver image")
        raw = sys.stdin.buffer.read(8193)
        require(0 < len(raw) <= 8192,"joined receipt size")
        def unique(rows):
            out={}
            for k,v in rows:
                require(k not in out,"duplicate joined receipt key")
                out[k]=v
            return out
        joined=json.loads(raw,object_pairs_hook=unique)
        db=Path("/state/e32-lab/e32-verify-service/1-CACHE_CONNECTION_FAILURE") / DB
        result=durable_owner_readback(joined,db,source)
    except (OSError,ValueError,TypeError,KeyError,sqlite3.Error):
        raise SystemExit("E32_DURABLE_READBACK_REJECTED") from None
    print(json.dumps(result,sort_keys=True))


if __name__=="__main__":
    main()
