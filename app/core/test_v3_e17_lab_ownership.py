"""Real PostgreSQL, disposable CI only; no Worker, Policy or external IdP."""
import os
import unittest
from unittest.mock import patch
from core import main
from core.v3_e17_lab_ownership import provision, read_tenant
from shared.db import db

BATCH = "b" * 64
IID = "INC-CI-INGEST-" + BATCH[:32]


class Ownership(unittest.TestCase):
    def setUp(self):
        if (os.getenv("DATABASE_URL") != "postgresql:///aiops_e17_ownership"
                or os.getenv("GITHUB_ACTIONS") != "true"):
            self.fail("dedicated CI database required")
        with db() as c:
            self.assertEqual(c.execute("select current_database()").fetchone(),
                             ("aiops_e17_ownership",))
            c.execute("TRUNCATE aiops.incidents,aiops.runs CASCADE")

    def create(self, tenant="ACME"):
        return provision(tenant=tenant, batch_sha256=BATCH, severity="P1")

    def test_create_and_idempotent_exact_owner(self):
        rid = self.create()
        self.assertEqual(read_tenant(IID, rid), "ACME")
        self.assertEqual(self.create(), rid)
        self.assertIsNone(read_tenant(IID, "RUN-" + "0" * 16))
        with self.assertRaises(ValueError):
            self.create("OTHER")
        with db() as c:
            self.assertEqual(c.execute("SELECT count(*) FROM aiops.e17_lab_ownership").fetchone(), (1,))
            self.assertEqual(c.execute("SELECT count(*) FROM aiops.run_events WHERE run_id=%s", (rid,)).fetchone(), (1,))

    def test_existing_legacy_incident_is_not_adopted(self):
        main.incident(main.IncidentIn(external_id=IID[4:],title="legacy",severity="P1",
                      source="v3-synthetic-ingestion",payload={"classification":"SYNTHETIC_INGESTION",
                      "batch_sha256":BATCH}), authorization="Bearer " + main.ADMIN)
        with self.assertRaises(ValueError):
            self.create()
        with db() as c:
            self.assertEqual(c.execute("SELECT count(*) FROM aiops.e17_lab_ownership").fetchone(), (0,))
            self.assertEqual(c.execute("SELECT count(*) FROM aiops.runs").fetchone(), (0,))

    def test_failure_rolls_back_incident_run_and_owner(self):
        original = main._create_run
        def fail(c,x):
            original(c,x)
            raise RuntimeError("fixture failure")
        with patch.object(main, "_create_run", side_effect=fail), self.assertRaises(RuntimeError):
            self.create()
        with db() as c:
            for table in ("incidents","runs","e17_lab_ownership","run_events"):
                self.assertEqual(c.execute("SELECT count(*) FROM aiops." + table).fetchone(), (0,))

    def test_changed_canonical_payload_or_run_denies_readback(self):
        rid = self.create()
        with db() as c:
            c.execute("UPDATE aiops.incidents SET payload='{}' WHERE incident_id=%s", (IID,))
        with self.assertRaises(ValueError):
            read_tenant(IID,rid)

    def test_missing_tenant_rejected(self):
        for value in (None,"","a b"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.create(value)
