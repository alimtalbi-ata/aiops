"""Offline E17 dossier contract. PostgreSQL mode only on a fresh Actions socket."""
import importlib
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "kit/release-lab"), str(ROOT / "kit")]
import named_e17_incident_proof as proof
import core_read
import ingestion_store
factory = importlib.import_module("poc-multiasset-observed")
RID, OTHER = "RUN-" + "A" * 16, "RUN-" + "B" * 16


def fixture(change=None):
    """Reuse the normalizer and persistence code. Stub transport and downstream receipts."""
    times = ["2026-12-21T00:00:0%dZ" % i for i in (0, 1, 2, 2)]
    with patch.object(factory, "now", side_effect=times), patch.object(factory.uuid, "uuid4") as uid:
        uid.return_value.hex = "a" * 32
        _, metric, event = factory.measured_signal_factory()
        records = [metric("baseline", [10.1] * 5),
                   event("fault", "Controlled lab response delay applied"),
                   metric("incident", [120.3] * 5),
                   event("http-log", "Lab HTTP log: 10 requests completed with status 200", kind="log")]
    if change:
        change(records)
    incident, = proof.ingest(records)["incidents"]
    batch = proof.digest(incident)
    iid = "INC-CI-INGEST-" + batch[:32]
    rows = []

    def store(port, body):
        ref = dict(evidence_id=f"EVD-{len(rows):016X}", payload_hash=proof.digest(body["payload"]))
        rows.append(dict(ref, **body))
        return ref

    with patch.object(core_read, "read_run", return_value={"run": {"mode": "DEMO", "incident_id": iid}}), \
            patch.object(ingestion_store, "post_legacy_evidence_json", store):
        refs = ingestion_store.persist(records, 18462, RID, core_config=())["stored_evidence"]
    native = dict(runs=[dict(run_id=RID, incident_id=iid, tenant_id="ACME", synthetic=True,
                             status="RESOLVED", batch_sha256=batch),
                        dict(run_id=OTHER, incident_id="INC-CI-INGEST-" + "b" * 32, tenant_id="ACME",
                             synthetic=True, status="CREATED")],
                  policy=[dict(run_id=r, decision="SIMULATE", state="PASS") for r in (RID, OTHER)])
    verified = dict(original_run_id=RID, comparison_run_id=OTHER, original_evidence=refs,
                    status="RECOVERED", production_authorized=False, causality_established=False,
                    operational_decision="DENY", action_receipt_sha256="a" * 64,
                    measurements=dict(baseline_ms=10.1, incident_ms=120.3, recovery_ms=10.4,
                                      within_baseline_tolerance=True))
    core = dict(run_id=RID, native=dict(learn="PENDING"),
                receipt=dict(verify_sha256=proof.digest(verified), learn_eligible=False,
                             hitl_receipt_sha256="b" * 64))
    temporal = dict(workflow_id=RID, temporal_run_id="00000000-0000-4000-8000-000000000001",
                    history_events=10, action_receipt_sha256="a" * 64)
    denial = dict(run_id=RID, identity=True, anonymous_refused=True, without_grant_refused=True,
                  production_authorized=False)
    submitted = dict(run_id=RID, explicit_refusal=True, production_authorized=False,
                     approval=dict(decision="SIMULATE_ONLY", receipt_sha256="b" * 64))
    return rows, dict(native=native, verified=verified, core=core, temporal=temporal,
                      denial=denial, submitted=submitted)


def offline(rows, data):
    return proof.project(lambda _: json.dumps(rows[::-1]), **data)


class Cases(unittest.TestCase):
    def test_one_incident_no_raw_signals_or_grant(self):
        record = offline(*fixture())
        self.assertEqual((record["unique"], record["correlated_incidents"]), (4, 1))
        self.assertEqual({k: r["kind"] for k, r in record["signals"].items()}, proof.KINDS)
        self.assertEqual(record["rule_review"], dict(hypothesis="INCIDENT_OBSERVED", supported=True,
                                                    root_cause="UNKNOWN", decision="DENY"))
        self.assertEqual(record["offline_empty_control"], dict(hypothesis="UNKNOWN", supported=False,
                                                              root_cause="UNKNOWN", decision="DENY"))
        self.assertEqual(record["policy"], "SIMULATE")
        self.assertEqual(record["verification"], "RECOVERED")
        self.assertEqual(record["learn"], "PENDING")
        for key in ("new_inference", "causality_established", "production_authorized"):
            self.assertIs(record[key], False)
        for raw in ("samples_ms", "message", "requests completed", "b" * 64, "provenance"):
            self.assertNotIn(raw, json.dumps(record))

    def test_missing_duplicate_substituted_or_extra_evidence(self):
        rows, data = fixture()
        for bad in (rows[:-1], [rows[1], *rows[1:]], rows + rows[:1],
                    [dict(rows[0], payload_hash="f" * 64), *rows[1:]]):
            with self.assertRaises(ValueError):
                offline(bad, data)
        rows[0]["payload"]["run_id"] = OTHER
        with self.assertRaises(ValueError):
            offline(rows, data)

    def test_even_rehashed_mixed_or_reordered_signals_fail(self):
        for change in (lambda r: r[1].update(id="b" * 32 + "-fault"),
                       lambda r: r[1]["enterprise"].update(occurred_at="2026-12-21T00:00:05Z"),
                       lambda r: r[3]["enterprise"].update(message="unrelated observation"),
                       lambda r: r[2]["enterprise"].update(application_id="NODE-CI-ENT-APP-HR")):
            rows, data = fixture(change)
            with self.assertRaises(ValueError):
                offline(rows, data)

    def test_foreign_or_unbound_receipts(self):
        for edit in (lambda x: x["verified"].update(comparison_run_id=RID),
                     lambda x: x["native"]["policy"][0].update(decision="ALLOW"),
                     lambda x: x["native"]["runs"][0].update(tenant_id="OTHER"),
                     lambda x: x["native"]["runs"][0].update(batch_sha256="c" * 64),
                     lambda x: x["core"]["native"].update(learn="PASS"),
                     lambda x: x["verified"]["measurements"].update(recovery_ms=500),
                     lambda x: x["temporal"].update(action_receipt_sha256="c" * 64),
                     lambda x: x["denial"].update(without_grant_refused=False),
                     lambda x: x["submitted"].update(explicit_refusal=False),
                     lambda x: x["submitted"]["approval"].update(receipt_sha256="d" * 64)):
            rows, data = fixture()
            edit(data)
            with self.assertRaises(ValueError):
                offline(rows, data)

    def test_reject_invalid_run_before_sql(self):
        with self.assertRaises(ValueError):
            proof.signal_rows(lambda _: self.fail("unexpected SQL"), "foreign", "INC-CI-INGEST-" + "a" * 32)


def check_postgres():
    # A new UNIX-only, one-use cluster created by the workflow.
    tmp = Path(os.environ["PGHOST"]).resolve()
    proof.require(os.environ["RUNNER_ENVIRONMENT"] == "github-hosted"
                  and tmp.parent == Path(os.environ["RUNNER_TEMP"]).resolve()
                  and tmp.name.startswith("incident.") and (tmp / "db/PG_VERSION").is_file(),
                  "requires disposable hosted cluster")

    def sql(statement):
        return subprocess.check_output(["psql", "-X", "-qAt", "-h", str(tmp), "-p", "26481",
                                        "-d", "postgres", "-v", "ON_ERROR_STOP=1"],
                                       input=statement, text=True).strip()

    proof.require(sql("SHOW listen_addresses;") == "" and sql("SHOW data_directory;") == str(tmp / "db"),
                  "unsafe PostgreSQL target")
    rows, data = fixture()
    iid = data["native"]["runs"][0]["incident_id"]
    sql(f"""CREATE SCHEMA aiops;
CREATE TABLE aiops.e17_lab_ownership(run_id text PRIMARY KEY, incident_id text, tenant_id text);
INSERT INTO aiops.e17_lab_ownership VALUES ('{RID}', '{iid}', 'ACME');
CREATE TABLE aiops.evidence AS SELECT * FROM jsonb_to_recordset($fixture${json.dumps(rows)}$fixture$)
 AS e(evidence_id text, payload_hash text, source text, provenance jsonb, payload jsonb);
INSERT INTO aiops.evidence VALUES ('ignored', '', 'v3-synthetic-ingestion',
 jsonb_build_object('run_id', '{RID}', 'synthetic', false), '{{}}');""")
    proof.require(proof.project(sql, **data) == offline(rows, data), "SQL projection differs")
    sql("UPDATE aiops.e17_lab_ownership SET tenant_id='OTHER';")
    with unittest.TestCase().assertRaisesRegex(ValueError, "four original signals"):
        proof.project(sql, **data)
    print("PostgreSQL ephemeral readback PASS: 4 signals, 1 incident, foreign tenant refused")


if __name__ == "__main__":
    if sys.argv[1:] == ["--postgres"]:
        check_postgres()
    else:
        unittest.main()
