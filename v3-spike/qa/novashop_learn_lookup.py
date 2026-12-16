"""Read-only LAB lookup over the two independently pinned NovaShop archives."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sqlite3
from types import SimpleNamespace

import novashop_retained_learn_audit as s3
import novashop_redis_retained_learn_audit as redis
from autonomous_resolution_memory import catalog_for_run
from enterprise_context import digest
from learned_rag_references import NOVASHOP, NOVASHOP_REDIS, references


def _check(ok):
    if not ok:
        raise ValueError("unverified NovaShop history")


def _clock(root, relative, fingerprint):
    path = root / relative
    def connect():
        _check(path.is_file() and not path.is_symlink() and path.stat().st_size <= 4*1024*1024)
        _check(hashlib.sha256(path.read_bytes()).hexdigest() == fingerprint)
        return sqlite3.connect(path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)
    return SimpleNamespace(connect=connect)


class RetainedLearn:
    """Deployment-owned archive roots only. Never opens the active product DB."""
    def __init__(self, s3_root, redis_root):
        self._sources = {}
        self._runs = {}
        for resource, root, module, database in (
            (NOVASHOP, s3_root, s3, "e34.sqlite3"),
            (NOVASHOP_REDIS, redis_root, redis, "ai-ledger/enterprise-e2/world.sqlite3"),
        ):
            for name in module.PINS:
                path = root / name
                _check(not path.is_symlink() and path.resolve().is_relative_to(root.resolve()))
            audit = module.audit(root)
            _check(audit["result"] == "PASS" and audit["production_authorized"] is False)
            clock = _clock(root, database, module.PINS[database])
            self._sources[resource] = (clock, audit)
            for key in ("source_run_id", "comparison_run_id"):
                rid = audit[key]
                _check(rid not in self._runs)
                self._runs[rid] = resource

    def by_run(self, rid):
        """Project only identifiers and verdicts, never raw business payloads."""
        if not isinstance(rid, str) or not re.fullmatch(r"RUN-[A-F0-9]{16}", rid):
            raise ValueError("invalid run")
        if rid not in self._runs:
            return None
        resource = self._runs[rid]
        clock, audit = self._sources[resource]
        entry, = catalog_for_run(clock, rid)["cases"]
        case = entry["case"]
        _check(case["case_id"] == audit["learn_case_id"] and case["scope"] == resource
               and digest(case) == entry["case_sha256"] == audit["learn_case_sha256"]
               and case["outcome"] == "RECOVERED" and case["operational_decision"] == "DENY"
               and all(case[k] is False for k in ("observed_evidence", "production_authorized",
                                                    "action_authorized", "causality_established")))
        return dict({k: case[k] for k in ("case_id", "scope", "incident_type", "source_run_id",
                                         "comparison_run_id", "learned_at", "outcome")},
                    archive_run_id=audit["archive_run_id"], archive_artifact_id=audit["archive_artifact_id"],
                    source_sha=audit["source_sha"], case_sha256=entry["case_sha256"],
                    historical_only=True, observed_evidence=False, action_authorized=False,
                    production_authorized=False, operational_decision="DENY")

    def lookup(self, resource, run_ids, evidence):
        """Return the existing RAG citation format, scoped to a verified family."""
        if resource not in self._sources:
            return []
        _check(type(run_ids) in (tuple, list) and run_ids and all(
            isinstance(r, str) and re.fullmatch(r"RUN-[A-F0-9]{16}", r) for r in run_ids))
        clock, audit = self._sources[resource]
        refs = references(clock, resource, run_ids, evidence)
        _check(len(refs) <= 1 and all(r["reference_id"] == audit["learn_case_id"]
               and r["sha256"] == audit["learn_case_sha256"] and r["resource"] == resource
               and r["observed_evidence"] is False for r in refs))
        return refs

    def index(self):
        return [self.by_run(a["source_run_id"]) for _, a in self._sources.values()]


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("s3", type=Path)
    p.add_argument("redis", type=Path)
    p.add_argument("--run")
    args = p.parse_args()
    catalog = RetainedLearn(args.s3, args.redis)
    rows = catalog.index() if args.run is None else [catalog.by_run(args.run)]
    if None in rows:
        p.error("run absent from the two verified archives")
    print(json.dumps({"classification": "NOVASHOP_HISTORICAL_LAB_ONLY", "cases": rows,
                      "live_readback": False, "new_model_calls": 0, "new_actions": 0,
                      "production_authorized": False}, indent=2, sort_keys=True))
