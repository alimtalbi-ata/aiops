"""Replay a pinned private LAB case, using loopback fixture providers only."""
from contextlib import closing
from datetime import datetime, timedelta
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import sys
import zipfile

from autonomous_resolution_memory import catalog_for_run, load
from enterprise_context import digest
from learned_rag_references import NOVASHOP, references

SOURCE = "785d062ecd9143fd98f504f043009b8aaf7e5ac2"
ARCHIVE = "80d1f3f878e6a3111ec56194a7576562e80f9713b54ccd611aaf4dcf1e79ec16"


def require(condition, label):
    if not condition:
        raise ValueError(label)


class Snapshot:
    def __init__(self, data):
        self.data = data

    def connect(self):
        db = sqlite3.connect(":memory:")
        db.deserialize(self.data)
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA query_only=ON")
        return db


def review_reuse(clock, learned, citation):
    """E18-shaped synthetic projection only. Does not extend CMDB admission."""
    from tempfile import TemporaryDirectory
    from ai_invocation_ledger import InvocationLedger
    from gamma_ai_telemetry import decision_snapshot
    from test_rag_model_advisory import provider

    def empty_catalog(rid, scope, query):
        return {"state": "PRE_E7_UNAVAILABLE", "logical_tick": None}

    groups = []
    runs = []
    for index, resource in enumerate((NOVASHOP, "NODE-CI-ENT-NOVASHOP-MEDIA")):
        rid = "RUN-" + ("D" if index == 0 else "E") * 16
        runs.append(rid)
        time = (learned + timedelta(seconds=index + 2)).strftime("%Y-%m-%dT%H:%M:%SZ")
        ref = dict(evidence_id=f"EVD-{9000+index:016X}", run_id=rid,
                   incident_id="INC-CI-INGEST-" + rid[-1].lower()*32,
                   payload_hash=digest([resource, time]))
        signal = dict(event_id=f"demo-{index}", source="metric:lab-monitor",
                      occurred_at=time, sha256=digest(ref), evidence_refs=[ref])
        groups.append(dict(candidate_group_id=f"demo-group-{index}", resource=resource,
                           first_at=time, last_at=time, signals=[signal]))
    edge = dict(source_id=groups[1]["resource"], target_id=NOVASHOP, relation_type="requires")
    link = dict(dependent_group_id=groups[1]["candidate_group_id"],
                dependency_group_id=groups[0]["candidate_group_id"],
                dependent_resource=edge["source_id"], dependency_resource=NOVASHOP,
                relationship="TEMPORAL_DEPENDENCY_CANDIDATE_NOT_CAUSAL_PROOF", path=[edge])
    history = dict(classification="SYNTHETIC_HISTORICAL_CORRELATION_PREVIEW",
                   tenant="synthetic-demo", run_ids=runs, groups=groups, undated=[],
                   candidates=[link], candidates_truncated=False, graph_sha256=digest([edge]),
                   production_authorized=False, causality_established=False,
                   incidents_created=False, tenant_acl_qualified=False, operational_decision="DENY")

    def uncertain(out):
        out["reference_reviews"] = {key: "UNCERTAIN" for key in out["reference_reviews"]}

    outcomes = {}
    for name, am, cm, expected in (("agreement", None, None, "CANDIDATE_ONLY"),
                                   ("critic_uncertain", None, uncertain, "DISPUTED"),
                                   ("analyst_uncertain", uncertain, None, "DISPUTED")):
        with TemporaryDirectory() as root:
            ledger = InvocationLedger(root)
            # Copy just the verified historical row. Never write to the E34 snapshot.
            with closing(clock.connect()) as src, closing(ledger.clock.connect()) as db, db:
                row, = src.execute("SELECT case_id,source_run_id,payload,payload_hash "
                                   "FROM measured_resolution_memory WHERE case_id=?",
                                   (citation["reference_id"],)).fetchall()
                db.execute("CREATE TABLE measured_resolution_memory (case_id TEXT PRIMARY KEY, "
                           "source_run_id TEXT UNIQUE NOT NULL, payload TEXT NOT NULL, payload_hash TEXT NOT NULL)")
                db.execute("INSERT INTO measured_resolution_memory VALUES(?,?,?,?)", row)
            ledger.clock.historical_documents = empty_catalog
            with provider("fixture-a", "ANALYST", am) as (a, ar), provider("fixture-c", "CRITIC", cm) as (c, cr):
                saved = ledger.execute_rag(history, a, c)
            result = saved["assessment"]
            reopened = InvocationLedger(root)
            view = decision_snapshot(reopened.clock, saved["review_id"], runs)
            decision = view["decision"]
            require(view["receipt_sha256"] == saved["receipt_sha256"] and
                    view["decision_sha256"] == digest(decision) and
                    view["inference_performed"] is view["action_authorized"] is False and
                    decision["state"] == expected and decision["operational_decision"] == "DENY",
                    "reopened decision")
            ref, = decision["learned_references"]
            require(ref["citation_id"] == citation["citation_id"] and
                    ref["observed_evidence"] is False and "excerpt" not in ref and
                    ref["model_reviews"] == {role: votes[ref["citation_id"]]
                                             for role, votes in result["reference_reviews"].items()} and
                    {r["run_id"] for r in decision["observed_evidence"]} == set(runs),
                    "reopened Learn votes")
            try:
                decision_snapshot(reopened.clock, saved["review_id"], [runs[0], citation["run_id"]])
            except ValueError:
                pass
            else:
                raise ValueError("foreign readback accepted")
        require(len(ar) == len(cr) == 1 and len(result["invocations"]) == 2, "fixture calls")
        for role, payloads, change in (("ANALYST", ar, am), ("CRITIC", cr, cm)):
            candidate, = payloads[0]["candidates"]
            projected, = candidate["reference_context"]
            require(projected["citation_id"] == "R001" and projected["observed_evidence"] is False
                    and candidate["evidence_ids"] == ["E001", "E002"], "wire namespaces")
            require(all(value not in json.dumps(payloads) for value in
                        (citation["reference_id"], citation["run_id"], citation["sha256"],
                         citation["citation_id"])), "private identity disclosed")
            verdict = "UNCERTAIN" if change else "APPLICABLE_CHECK"
            require(result["reference_reviews"][role] == {citation["citation_id"]: verdict}, "binding")
        require(result["operational_decision"] == "DENY" and result["production_authorized"] is False
                and result["causality_established"] is False and result["state"] == expected, name)
        outcomes[name] = result["state"]
    return outcomes


def replay(path):
    with path.open("rb") as stream:
        require(sha256(stream.read()).hexdigest() == ARCHIVE, "archive digest")
        with zipfile.ZipFile(stream) as z:
            require(z.testzip() is None, "archive integrity")
            report = json.loads(z.read("e34.json"))
            require(report["source_sha"] == z.read("sha.txt").decode().strip() == SOURCE, "source")
            clock = Snapshot(z.read("e34.sqlite3"))
    for flag in ("policy_admission_consumed", "aiops_worker_executed", "private_verify_attested"):
        require(report[flag] is True, flag)
    for flag in ("aiops_verify_attested", "learn_eligible", "production_authorized"):
        require(report[flag] is False, flag)
    checks = report["private_verify"]["checks"]
    require(len(checks) == 5 and all(v is True for v in checks.values()), "private checks")
    require(report["result"] == report["private_learn_result"] ==
            report["private_core_closure_result"] == "PASS", "private closure")
    case = report["private_learn"]["case"]
    ident = case["case_id"]
    sha = digest(case)
    require(load(clock, ident) == case and sha == report["private_learn"]["case_sha256"], "case")
    source = case["source_run_id"]
    comparison = case["comparison_run_id"]
    require(source == report["temporal_history"]["workflow_id"] ==
            report["original_run_readback"]["run_id"], "workflow binding")
    require(comparison == report["verify_comparison"]["comparison_run"]["run_id"] and
            case["verification_sha256"] == report["private_verify_sha256"], "comparison")
    with closing(clock.connect()) as db:
        require(db.execute("PRAGMA integrity_check").fetchall() == [("ok",)], "database")
        require(db.execute("SELECT run_id, consumed_at IS NOT NULL FROM lab_admissions").fetchall()
                == [(source, 1)], "admission")
    for run in (source, comparison):
        require(catalog_for_run(clock, run)["cases"] == [{"case": case, "case_sha256": sha}], "catalog")

    learned = datetime.fromisoformat(case["learned_at"])
    current = "RUN-9999999999999999"
    fresh = dict(run_id=current, evidence_id="EVD-9999999999999999",
                 payload_hash=digest({"synthetic": True}),
                 occurred_at=(learned + timedelta(seconds=2)).strftime("%Y-%m-%dT%H:%M:%SZ"))

    def lookup(items, run=current):
        return references(clock, NOVASHOP, [run], items)

    citation, = lookup([fresh])
    require(citation["citation_id"] == "REF-" + digest(
        {"learned_case": ident, "sha256": sha, "resource": NOVASHOP}) and
        citation["observed_evidence"] is False and citation["run_id"] == source and
        citation["reference_id"] == ident and citation["sha256"] == sha and
        case["action"] not in citation["excerpt"], "reference only")
    for run in (source, comparison):
        require(not lookup([dict(fresh, run_id=run)], run), "same run")
    require(not lookup([dict(fresh, occurred_at=learned.strftime("%Y-%m-%dT%H:%M:%SZ"))]), "cutoff")
    old = case["original_evidence"] + case["comparison_evidence"]
    for ref in old:
        require(not lookup([fresh, dict(fresh, evidence_id=ref["evidence_id"])]), "replayed evidence")
    outcomes = review_reuse(clock, learned, citation)
    require(load(clock, ident) == case, "case changed")
    return dict(source_sha=SOURCE, archive_sha256=ARCHIVE, private_case_sha256=sha,
                citation_id=citation["citation_id"], synthetic_lookup=True, new_model_calls=0,
                historical_ids_excluded=len(old), historical_runs_excluded=2,
                fixture_reviews=outcomes, reopened_reviews=len(outcomes), foreign_scopes_denied=len(outcomes),
                fixture_http_calls=6, cutoff_excluded=True, production_authorized=False, l4="HOLD")


if __name__ == "__main__":
    print(json.dumps(replay(Path(sys.argv[1])), sort_keys=True))
