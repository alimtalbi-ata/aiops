"""E34 SQL integration with synthetic owner receipts and a private PostgreSQL cluster."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from core import v3_novashop_s3_reconcile as core
from test_novashop_s3_closure_plan import PIN, fixture


@unittest.skipUnless(os.getenv("E34_TEST_POSTGRES") == "1", "requires local PostgreSQL binaries")
class ClosureAtomicity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import psycopg
        from psycopg.types.json import Jsonb

        # No external DSN. The server accepts only private Unix socket connections.
        tmp = tempfile.TemporaryDirectory(dir="/tmp")
        cls.addClassCleanup(tmp.cleanup)
        data = Path(tmp.name) / "data"
        subprocess.run(["initdb", "-D", data, "-U", "aiops", "-A", "trust"], check=True)
        cmd = ["pg_ctl", "-D", data, "-w"]
        subprocess.run(cmd + ["-l", tmp.name + "/log", "-o",
                              f"-k {tmp.name} -c listen_addresses=''", "start"], check=True)
        cls.addClassCleanup(subprocess.run, cmd + ["-m", "fast", "stop"], check=True)

        def connect():
            conn = psycopg.connect(host=tmp.name, port=5432, dbname="postgres",
                                   user="aiops", autocommit=True, options="-c statement_timeout=5000")
            cls.addClassCleanup(conn.close)
            return conn

        cls.writer, cls.reader = connect(), connect()
        root = Path(__file__).resolve().parents[2]
        for migration in (
            "db/migrations/001_schema.sql",
            "db/migrations/004_operational_model.sql",
            "db/migrations/008_event_idempotency.sql",
            "v3-spike/kit/poc-execution-receipts.sql",
        ):
            cls.writer.execute((root / migration).read_text(encoding="utf-8"))

        run, original, *receipts = fixture()
        cls.receipts = tuple(receipts)
        cls.rid = run["run_id"]
        iid = run["incident_id"]
        cls.writer.execute("""
            INSERT INTO aiops.incidents
                (incident_id, external_id, title, severity, state, opened_at, source, synthetic, payload)
            VALUES (%s, %s, 'E34', 'P3', 'OPEN', now(), 'v3-synthetic-ingestion', true, %s)
        """, (iid, iid.removeprefix("INC-"), Jsonb({
            "classification": "SYNTHETIC_INGESTION", "batch_sha256": "a" * 64})))
        cls.writer.execute("""
            INSERT INTO aiops.runs(run_id,incident_id,mode,scenario_id,status,idempotency_key)
            VALUES (%s,%s,'DEMO','CI-INGEST','CREATED','e34-test')
        """, (cls.rid, iid))
        observations = original["observations"]
        fault = observations["FAULT"]["observation_sha256"]
        for ref in original["evidence"]:
            role = ref["observation_role"]
            payload = dict(run_id=cls.rid, incident_id=iid, observation_role=role,
                           observation=observations[role])
            cls.writer.execute("""
                INSERT INTO aiops.evidence
                    (evidence_id,source,external_id,claim,confidence,provenance,payload_hash,payload)
                VALUES (%s,%s,%s,'E34',1,%s,%s,%s)
            """, (ref["evidence_id"], core.SOURCE, f"e34-{fault[:32]}-{role.lower()}",
                  Jsonb(dict(run_id=cls.rid, synthetic=True)), ref["payload_hash"], Jsonb(payload)))

        cls.writer.execute("""
            CREATE FUNCTION aiops.fail_e34() RETURNS trigger LANGUAGE plpgsql AS $$
            DECLARE n int;
            BEGIN
                SELECT count(*) INTO n FROM aiops.run_events WHERE run_id = NEW.run_id;
                RAISE EXCEPTION 'E34 % after % events', TG_OP, n USING ERRCODE = 'P3401';
            END $$;
        """)

    def close_run(self):
        return core._record_closure(
            self.writer, self.rid, 1, read_owner=lambda: self.receipts,
            expected_oci_image=PIN, installation_sha256="b" * 64,
            confirm_runtime=lambda: "b" * 64, admit_database=lambda db: db is self.writer)

    def state(self):
        run = self.reader.execute("""
            SELECT status,version,started_at,completed_at FROM aiops.runs WHERE run_id=%s
        """, (self.rid,)).fetchone()
        events = self.reader.execute("""
            SELECT sequence,status,event_id,event_key,payload FROM aiops.run_events
            WHERE run_id=%s ORDER BY sequence
        """, (self.rid,)).fetchall()
        return run, events

    def test_rollback_retry_and_replay(self):
        import psycopg

        self.assertNotEqual(self.writer.info.backend_pid, self.reader.info.backend_pid)
        initial = self.state()
        self.assertEqual(initial, (("CREATED", 1, None, None), []))
        for table, op, condition, count in (
            ("run_events", "INSERT", "NEW.event_type = 'E34_TERMINAL_RECONCILED'", 1),
            ("runs", "UPDATE", "NEW.status = 'RESOLVED'", 2),
        ):
            with self.subTest(operation=op):
                self.writer.execute(f"""
                    CREATE TRIGGER inject BEFORE {op} ON aiops.{table}
                    FOR EACH ROW WHEN (NEW.run_id = '{self.rid}' AND {condition})
                    EXECUTE FUNCTION aiops.fail_e34()
                """)
                try:
                    with self.assertRaises(psycopg.Error) as failure:
                        self.close_run()
                    self.assertEqual(failure.exception.sqlstate, "P3401")
                    self.assertEqual(failure.exception.diag.message_primary,
                                     f"E34 {op} after {count} events")
                    self.assertEqual(self.writer.info.transaction_status, psycopg.pq.TransactionStatus.IDLE)
                    self.assertEqual(self.state(), initial)
                finally:
                    self.writer.execute(f"DROP TRIGGER inject ON aiops.{table}")

        self.assertFalse(self.close_run()["idempotent"])
        committed = self.state()
        self.assertEqual(committed[0][:2], ("RESOLVED", 3))
        self.assertTrue(all(committed[0][2:]))
        self.assertEqual([row[:2] for row in committed[1]], [(1, "RUNNING"), (2, "RESOLVED")])
        self.assertTrue(self.close_run()["idempotent"])
        self.assertEqual(self.state(), committed)
