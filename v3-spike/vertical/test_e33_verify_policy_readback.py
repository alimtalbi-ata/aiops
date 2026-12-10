"""Prove actual Policy consume -> independent readback plus action journal."""
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import sqlite3
import time
import unittest

from e33_verify_policy_readback import bind_from_journals, read_consumption
from e33_verify_measurement import digest
from policy.lab_admission_journal import N8nEnterpriseAdmissionJournal
from test_e33_verify_measurement import ARGS, RUN, TARGET, result


class PolicyReadback(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        home = Path(temp.name)
        self.action_db, self.policy_db = home / "action.db", home / "policy.db"
        family = "VCENTER_API_DOWN"
        self.incident_id = "INC-N8N-LAB-VCENTER_API_DOWN-POLICY1"
        profile = N8nEnterpriseAdmissionJournal.PROFILE
        action, resource = N8nEnterpriseAdmissionJournal.SCOPES[family]
        p = {"classification":"N8N_ENTERPRISE_PROXY_PRIVATE_PREFLIGHT_ONLY",
             "profile":profile, "run_id":RUN, "incident_id":self.incident_id,
             "target_id":TARGET, "owner_id":"d"*32, "incident_type":family,
             "lab_action":{"action":action,"resource":resource,"target_id":TARGET},
             "review_record_sha256":"a"*64,"evidence_record_sha256":"b"*64,
             "binding_sha256":"c"*64,"observation_sha256":"d"*64,
             "deadline_monotonic_ns":time.monotonic_ns()+30*10**9, "max_attempts":0,
             "action_authorized":False,"production_authorized":False,"operational_decision":"DENY"}
        r = "N8N-" + digest([RUN,p["review_record_sha256"]])[:32]
        auth = {"classification":"VERIFIED_N8N_LAB_AUTHORIZATION_ONLY", "review_id":r,
                "run_id":RUN, "plan_sha256":digest(p), "decision":"APPROVED_LAB_ONLY",
                "production_authorized":False}
        writer = N8nEnterpriseAdmissionJournal(lambda:sqlite3.connect(self.policy_db),
                      lambda _:p, lambda:True, lambda _:{**auth,"authorization_sha256":digest(auth)})
        grant = writer.issue(r)
        self.admission_id = grant["admission_id"]
        used = writer.consume(self.admission_id,grant["admission_sha256"],RUN)
        self.row = result(3)
        effect = self.row["effect"]
        now = datetime.now(timezone.utc).isoformat()
        effect.update(binding=used["binding"], args={**grant,"review_id":r,"plan_sha256":digest(p)},
                      effect_invoked_at=now, completed_at=now, policy_readback_sha256=digest(used))
        self.row["readback"].update(admission_id=self.admission_id,action_sha256=digest(effect))
        self.row["readback"]["probe"]["observed_at"] = now
        with closing(sqlite3.connect(self.action_db)) as db, db:
            db.execute("CREATE TABLE n8n_e33_action_attempts (admission_id TEXT PRIMARY KEY,"
                       "run_id TEXT NOT NULL UNIQUE,target_id TEXT NOT NULL UNIQUE,state TEXT NOT NULL,"
                       "payload TEXT NOT NULL,payload_hash TEXT NOT NULL)")
            db.execute("INSERT INTO n8n_e33_action_attempts VALUES (?,?,?,?,?,?)",
                       (self.admission_id,RUN,TARGET,"COMPLETED",json.dumps(effect),digest(effect)))

    def read(self, policy=None, row=None):
        return bind_from_journals(self.row if row is None else row, journal=self.action_db,
                                  policy_journal=self.policy_db if policy is None else policy,
                                  admission_id=self.admission_id, **ARGS)

    def test_exact_native_policy_receipt_and_failed_recovery_are_preserved(self):
        before = (self.action_db.read_bytes(), self.policy_db.read_bytes())
        out = self.read()
        self.assertEqual(out["incident_id"], self.incident_id)
        self.assertEqual(out["policy_consumption_sha256"], self.row["effect"]["policy_readback_sha256"])
        self.assertEqual(out["measured_verdict"], "NOT_RECOVERED")
        self.assertIs(out["canonical_verify"], False)
        self.assertIs(out["core_written"], False)
        self.assertEqual(before, (self.action_db.read_bytes(), self.policy_db.read_bytes()))

    def test_consumption_is_independent_and_no_file_is_created(self):
        missing = self.policy_db.parent / "missing.db"
        with self.assertRaises(FileNotFoundError):
            self.read(policy=missing)
        self.assertFalse(missing.exists())
        with self.assertRaisesRegex(ValueError, "independent"):
            self.read(policy=str(self.action_db))
        with closing(sqlite3.connect(self.policy_db)) as db, db:
            db.execute("UPDATE lab_admissions SET consumed_at=NULL")
        with self.assertRaisesRegex(ValueError, "not consumed"):
            self.read()

    def test_foreign_target_timestamp_and_consumption_hash_are_refused(self):
        effect = self.row["effect"]
        with self.assertRaisesRegex(ValueError, "target"):
            read_consumption(self.policy_db, action=effect, run_id=RUN, target_id="9"*32)
        with self.assertRaisesRegex(ValueError, "durable Policy"):
            read_consumption(self.policy_db, action={**effect,"policy_readback_sha256":"1"*64},
                             run_id=RUN,target_id=TARGET)
        with self.assertRaisesRegex(ValueError, "missing timestamp"):
            read_consumption(self.policy_db, action={k:v for k,v in effect.items() if k != "effect_invoked_at"},
                             run_id=RUN,target_id=TARGET)
        with self.assertRaisesRegex(ValueError, "timestamp"):
            read_consumption(self.policy_db, action={**effect,"effect_invoked_at":"2020-01-01T00:00:00Z"},
                             run_id=RUN,target_id=TARGET)
        with closing(sqlite3.connect(self.policy_db)) as db, db:
            db.execute("UPDATE lab_admissions SET consumed_at='2099-01-01T00:00:00Z'")
        with self.assertRaisesRegex(ValueError, "timestamp"):
            self.read()
