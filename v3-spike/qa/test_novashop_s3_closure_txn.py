"""Integration against a dedicated PostgreSQL CI service with repository migrations."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import unittest

import psycopg
from core.v3_novashop_s3_reconcile import _record_closure
from novashop_s3_closure_txn import DATABASE, SOURCE, FIXTURE_INSTALLATION, qa_database, record_disposable_closure
from test_novashop_s3_closure_plan import PIN, fixture


class TransactionContract(unittest.TestCase):
    def open(self, dbname=DATABASE):
        return psycopg.connect(host="127.0.0.1",port=15434,dbname=dbname,user="postgres",
                               password="e34-disposable-ci-only",connect_timeout=3,autocommit=True)

    @classmethod
    def setUpClass(cls):
        instance=cls()
        root=Path(__file__).resolve().parents[2]
        with instance.open() as c:
            for filename in ("001_schema.sql","004_operational_model.sql","008_event_idempotency.sql"):
                c.execute((root/"db/migrations"/filename).read_text(),prepare=False)

    def setUp(self):
        self.c=self.open();self.addCleanup(self.c.close)
        self.c.execute("TRUNCATE aiops.run_events, aiops.evidence, aiops.runs, aiops.incidents CASCADE")
        run, original, *self.owner=fixture()
        self.rid=run["run_id"]; self.iid=run["incident_id"]
        incident={"classification":"SYNTHETIC_INGESTION","batch_sha256":"a"*64}
        self.c.execute(
            """INSERT INTO aiops.incidents(incident_id,external_id,title,severity,state,opened_at,source,synthetic,payload)
            VALUES(%s,%s,'synthetic','P3','OPEN',now(),'v3-synthetic-ingestion',true,%s::jsonb)""",
            (self.iid,self.iid[4:],json.dumps(incident)))
        self.c.execute(
            """INSERT INTO aiops.runs(run_id,incident_id,mode,scenario_id,status,version,idempotency_key)
            VALUES(%s,%s,'DEMO','CI-INGEST','CREATED',1,%s)""",(self.rid,self.iid,"fixture-"+self.rid))
        for ref in original["evidence"]:
            role=ref["observation_role"]
            payload={"observation_role":role,"run_id":self.rid,"incident_id":self.iid,"observation":original["observations"][role]}
            self.c.execute(
                """INSERT INTO aiops.evidence(evidence_id,source,external_id,claim,confidence,provenance,payload_hash,payload)
                VALUES(%s,%s,%s,'synthetic',0,%s::jsonb,%s,%s::jsonb)""",
                (ref["evidence_id"],SOURCE,"e34-"+"f"*32+"-"+role.lower(),
                 json.dumps({"run_id":self.rid,"synthetic":True}),ref["payload_hash"],json.dumps(payload)))

    def persist(self,c=None):
        return record_disposable_closure(c or self.c,self.rid,1,read_owner=lambda:tuple(self.owner),expected_oci_image=PIN)

    def inspect(self):
        with self.open() as c:
            return (c.execute("SELECT status,version FROM aiops.runs WHERE run_id=%s",(self.rid,)).fetchone(),
                    c.execute("SELECT event_type,status FROM aiops.run_events WHERE run_id=%s ORDER BY sequence",(self.rid,)).fetchall())

    def test_exact_retry_after_reconnect(self):
        p=self.persist()
        with self.open() as other: retry=self.persist(other)
        self.assertFalse(p["idempotent"])
        self.assertEqual(retry,{**p,"idempotent":True})
        self.assertEqual(self.inspect(),(("RESOLVED",3),[("STATE_TRANSITION","RUNNING"),("E34_TERMINAL_RECONCILED","RESOLVED")]))
        self.owner[-1]["checks"]["witness_intact"]=False
        self.owner[-1]["status"]="NOT_RECOVERED"
        with self.assertRaises(ValueError):self.persist()
        self.assertEqual(self.inspect()[0],("RESOLVED",3))

    def test_valid_not_recovered_is_blocked(self):
        self.owner[-1]["checks"]["order_replayed"]=False
        self.owner[-1]["status"]="NOT_RECOVERED"
        self.persist()
        self.assertEqual(self.inspect(),(("BLOCKED",3),[("STATE_TRANSITION","RUNNING"),("E34_TERMINAL_RECONCILED","BLOCKED")]))

    def test_refuse_mutated_evidence_stale_run_and_other_database(self):
        self.c.execute("UPDATE aiops.runs SET version=2 WHERE run_id=%s",(self.rid,))
        with self.assertRaises(ValueError):self.persist()
        self.assertEqual(self.inspect(),(("CREATED",2),[]))
        self.c.execute("UPDATE aiops.runs SET version=1 WHERE run_id=%s",(self.rid,))
        self.c.execute("UPDATE aiops.evidence SET payload_hash='mutated' WHERE source=%s",(SOURCE,))
        with self.assertRaises(ValueError):self.persist()
        with self.open("postgres") as other, self.assertRaises(ValueError):self.persist(other)
        self.assertEqual(self.inspect(),(("CREATED",1),[]))

    def test_second_event_failure_rolls_back_first_event_and_run(self):
        self.c.execute("ALTER TABLE aiops.run_events ADD CONSTRAINT qa_fail_terminal CHECK (event_type <> 'E34_TERMINAL_RECONCILED')")
        try:
            with self.assertRaises(psycopg.errors.CheckViolation):self.persist()
            self.assertEqual(self.inspect(),(("CREATED",1),[]))
        finally:
            self.c.execute("ALTER TABLE aiops.run_events DROP CONSTRAINT qa_fail_terminal")

    def test_two_writers_commit_only_one_pair(self):
        def attempt(_):
            with self.open() as c:return self.persist(c)["idempotent"]
        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sorted(pool.map(attempt,range(2))),[False,True])
        self.assertEqual(len(self.inspect()[1]),2)


    def test_refuse_runtime_change_after_acquiring_the_receipts(self):
        observations=iter((FIXTURE_INSTALLATION,"f"*64))
        with self.assertRaises(ValueError):
            _record_closure(self.c,self.rid,1,read_owner=lambda:tuple(self.owner),expected_oci_image=PIN,
                installation_sha256=FIXTURE_INSTALLATION,confirm_runtime=lambda:next(observations),
                admit_database=qa_database)
        self.assertEqual(self.inspect(),(("CREATED",1),[]))
