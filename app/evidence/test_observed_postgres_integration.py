"""Focused PostgreSQL integration test for observed Evidence repository.

Run only against an ephemeral test database with migrations 001, 002, 014.
"""
import base64
import hashlib
import os
import uuid
import unittest

import psycopg
from observed_write import write_observed_once, ObservedWriteConflict
from observed_readback import read_observed_for_principal

RUN = "RUN-ABCDEF0123456789"
TENANT = "observed-ci"
RAW = b'{"phase":"BASELINE","source":"synthetic"}'
SHA = hashlib.sha256(RAW).hexdigest()
PRINCIPAL = {"subject": "ci-trusted-server", "tenant_id": TENANT, "verified": True}


class ObservedPostgresIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.conn = psycopg.connect(os.environ["DATABASE_URL"])
        with cls.conn.cursor() as cur:
            cur.execute(
                "insert into aiops.runs(run_id,mode,scenario_id,status,idempotency_key) "
                "values (%s,%s,%s,%s,%s)",
                (RUN, "DEMO", "storage", "CREATED", "observed-integration-run"),
            )
            cur.execute(
                "insert into aiops.observed_run_owners(run_id,tenant_id) values (%s,%s)",
                (RUN, TENANT),
            )
        cls.conn.commit()

    @classmethod
    def tearDownClass(cls):
        # Ephemeral CI database; immutable evidence must not be deleted.
        cls.conn.close()

    def test_committed_insert_replay_conflict_and_independent_read(self):
        key = hashlib.sha256(b"ci-baseline").hexdigest()
        args = dict(conn=self.conn, principal=PRINCIPAL, tenant_id=TENANT,
                    run_id=RUN, external_id="baseline",
                    source_base64=base64.b64encode(RAW).decode(),
                    source_sha256=SHA, idempotency_key=key,
                    evidence_id="EVD-" + uuid.uuid4().hex)
        inserted = write_observed_once(**args)
        self.assertTrue(inserted["inserted"])
        self.conn.commit()

        with psycopg.connect(os.environ["DATABASE_URL"]) as independent:
            receipt = read_observed_for_principal(
                conn=independent, principal=PRINCIPAL, tenant_id=TENANT,
                run_id=RUN, external_id="baseline")
            self.assertEqual(receipt["source_bytes"], RAW)
            self.assertEqual(receipt["source_sha256"], SHA)

        replay = write_observed_once(**args)
        self.assertFalse(replay["inserted"])
        self.assertEqual(replay["evidence_id"], inserted["evidence_id"])
        self.conn.commit()

        with self.assertRaises(ObservedWriteConflict):
            write_observed_once(**{**args, "external_id": "different"})
        self.conn.rollback()


if __name__ == "__main__":
    unittest.main()
