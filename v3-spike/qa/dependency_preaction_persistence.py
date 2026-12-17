"""Real Core/Twin/Evidence pre-action observation publication and restart readback.

No inference, admission, Worker action or Learn. The persistent observation is
historical only; the monotonic live owner is never reconstructed from storage.
"""
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from contextlib import ExitStack

from dependency_component_archive import ROOTS, digest, require
from dependency_preaction import PreactionOwner, MAX_AGE_NS
from dependency_preaction_evidence import owner_rows, observation_rows, readback
from lab_service_dependency_fixtures import DependencyFixture
from core_ingest import create_and_persist, read_ingestion_evidence
from lab_context import get, dynamic_context
from enterprise_context import Graph, normalize
from ingestion_demo import ingest
from evidence_retrieval import index_references
from multidomain_capacity_persistence import port
from recovery_verify import verify_component_archive


def qualify(prior=None):
    require(os.environ.get("GITHUB_ACTIONS") == "true"
            and os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted"
            and os.environ.get("V3_ROOT") == "/tmp/aiops-v3-ci", "disposable hosted LAB required")
    sha = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    require(sha == os.environ.get("GITHUB_SHA"), "source mismatch")
    cp, tp, ep = port("core", 810), port("twin", 811), port("evidence", 812)
    token = os.environ["V3_LAB_TOKEN"]
    graph = Graph(get(tp, "/api/twin/graph"))

    def read_context(rid):
        return dynamic_context(cp, token, rid, tp, ep, "NODE-CI-ROOT",
                               include_signals=True, multiasset=True)

    def verify(rid, receipt, rows, refs):
        core, ctx = read_context(rid)
        corr = ingest(rows)["incidents"][0]
        observed = read_ingestion_evidence(ep, core["run"], corr, refs)
        require(index_references(observed) == index_references(refs), "independent Evidence mismatch")
        proof = readback(read_context, rid)
        require(proof["receipt"] == receipt and proof["incident_id"] == core["run"]["incident_id"]
                and proof["recorded_at"] == rows[0]["enterprise"]["occurred_at"]
                and index_references(proof["evidence"]) == index_references(refs)
                and ctx["root"] == receipt["observation"]["resource"], "durable observation mismatch")
        require(proof["root_cause"] == "UNKNOWN" and proof["operational_decision"] == "DENY"
                and all(proof[k] is False for k in ("live_freshness_attested", "worker_action_verified",
                                                   "action_authorized", "learn_eligible", "production_authorized")),
                "unexpected observation authority")
        try:
            verify_component_archive(read_context, rid)
        except ValueError:
            pass
        else:
            raise ValueError("preaction observation admitted as recovery archive")
        return proof

    if prior is not None:
        require(prior["source_sha"] == sha and prior["result"] == "PASS_PREACTION_PERSISTENCE_ONLY"
                and len(prior["cases"]) == 4, "foreign prior report")

    cases, runs, evidence, targets = [], set(), set(), set()
    for i, kind in enumerate(k for _ in range(2) for k in ROOTS):
        with ExitStack() as stack:
            if prior is None:
                target = stack.enter_context(DependencyFixture(kind))
                owner = PreactionOwner(target)
                target.inject()
                started = time.monotonic_ns()
                receipt = owner.observe()
                stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                rows = owner_rows(owner, receipt, stamp)
                for row in rows:
                    graph.validate_signal(ROOTS[kind], normalize(row["enterprise"], "event"))
                published = create_and_persist(rows, cp, token, ep)
                run = published["core"]["run"]
                refs = published["stored_evidence"]
                repeated = create_and_persist(rows[::-1] + [rows[0]], cp, token, ep)
                require(repeated["core"]["run"] == run
                        and index_references(repeated["stored_evidence"]) == index_references(refs),
                        "idempotency mismatch")
                rid = run["run_id"]
                proof = verify(rid, receipt, rows, refs)
                owner.read_for_review(receipt)
                elapsed = time.monotonic_ns() - started
                require(target.attempts == 0 and target.state == "FAULT", "unexpected intervention")
            else:
                saved = prior["cases"][i]
                receipt = saved["proof"]["receipt"]
                rid = saved["proof"]["run_id"]
                refs = saved["proof"]["evidence"]
                rows = observation_rows(receipt, saved["proof"]["recorded_at"])
                proof = verify(rid, receipt, rows, refs)
                require(proof == saved["proof"], "restart readback changed")
                # Historical measurement copied unchanged, not a new freshness check.
                elapsed = saved["publication_elapsed_ns"]
            require(receipt["observation"]["incident_type"] == kind
                    and type(elapsed) is int and 0 < elapsed <= MAX_AGE_NS
                    and rid not in runs, "invalid episode")
            idx = index_references(refs)
            target_id = receipt["observation"]["target_id"]
            require(len(idx) == 2 and not evidence.intersection(idx) and target_id not in targets,
                    "cross-episode scope mismatch")
            runs.add(rid); evidence.update(idx); targets.add(target_id)
            cases.append({"incident_type": kind, "publication_elapsed_ns": elapsed, "proof": proof})

    require(len(runs) == 4 and len(evidence) == 8 and len(targets) == 4, "incomplete campaign")
    # Read a real foreign Run through the trusted reader to exercise the scope fence.
    first, second = [c["proof"]["run_id"] for c in cases[:2]]
    try:
        readback(lambda _: read_context(second), first)
    except ValueError:
        pass
    else:
        raise ValueError("foreign Run accepted")
    report = {"classification": "V3_E32_REAL_PREACTION_PERSISTENCE", "source_sha": sha,
              "result": "PASS_PREACTION_PERSISTENCE_ONLY", "cases": cases,
              "runs": len(runs), "evidence": len(evidence), "targets": len(targets),
              "freshness_limit_ns": MAX_AGE_NS, "cross_run_rejected": True,
              "inference_performed": False, "worker_executions": 0, "policy_admissions": 0,
              "learn_eligible": False, "production_authorized": False}
    if prior is not None:
        require(report == prior, "restart report mismatch")
    return report


if __name__ == "__main__":
    require(len(sys.argv) in (2, 3) and sys.argv[1] in ("publish", "readback"), "invalid mode")
    require((sys.argv[1] == "publish" and len(sys.argv) == 2)
            or (sys.argv[1] == "readback" and len(sys.argv) == 3), "invalid arguments")
    prior = json.loads(Path(sys.argv[2]).read_text()) if len(sys.argv) == 3 else None
    print(json.dumps(qualify(prior), sort_keys=True))
