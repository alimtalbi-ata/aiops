"""Exercise the private durable SQLite reader on disk, without an action or a service."""
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from contextlib import closing
from hashlib import sha256

from dependency_cache_durable_readback import durable_owner_readback
from dependency_cache_policy_driver import CACHE_RESOURCE

SOURCE="1b71a83499a1c7b82c5dd70e3c406034cc13e8db"
RID="RUN-F17E000000000001"
INC="INC-CI-INGEST-"+"1"*32
AID="LAB-"+"2"*32
REVIEW="PAI-"+"3"*32
TARGET="4"*32
PIN="f17e0000-0000-4000-8000-000000000001"
FOREIGN_PIN="f17e0000-0000-4000-8000-000000000002"


def encoded(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False)


def digest(value):
    return sha256(encoded(value).encode()).hexdigest()


def samples(ok):
    return dict(samples=[{"status":"SUCCESS" if ok else "UNAVAILABLE","elapsed_ns":100} for _ in range(5)],
                successes=5 if ok else 0,failures=0 if ok else 5)


def fixture_documents():
    ident=dict(run_id=RID,incident_id=INC,review_id=REVIEW)
    action=dict(admission_id=AID,binding=dict(ident,incident_type="CACHE_CONNECTION_FAILURE",
                observation_sha256="5"*64,plan_sha256="6"*64,
                lab_action=dict(target_id=TARGET,resource=CACHE_RESOURCE)),policy_readback_sha256="7"*64,
                completed_at="2026-12-12T00:00:00+00:00",status="FIXTURE_ACTION_COMPLETED",
                production_authorized=False,executed_on_host=False,worker_action_verified=False,learn_eligible=False)
    action_hash=digest(action)
    verification=dict(ident,classification="SYNTHETIC_E32_LOCAL_FIXTURE_VERIFY",
        incident_type="CACHE_CONNECTION_FAILURE",measurement_classification="MEASURED_LOOPBACK_CACHE_PROXY",
        admission_id=AID,target_id=TARGET,observation_sha256="5"*64,
        action_receipt_sha256=action_hash,fresh_post_action_observation=True,production_authorized=False,
        action_authorized=False,worker_action_verified=False,causality_established=False,learn_eligible=False,
        operational_decision="DENY",component_verdict="NOT_RECOVERED",
        measurements=dict(baseline=samples(True),incident=samples(False),after=samples(False)))
    record=dict(classification="SYNTHETIC_E32_LOCAL_VERIFY_RECORD",recorded_at="2026-12-12T00:00:01+00:00",
                verification=verification,production_authorized=False,learn_eligible=False)
    return action,record


def make_fixture(path, pin=PIN, documents=None):
    action,record=fixture_documents() if documents is None else documents
    ident={k:action["binding"][k] for k in ("run_id","incident_id","review_id")}
    action_hash=digest(action)
    policy_hash=action["policy_readback_sha256"]
    pin_hash=digest(["E32_CACHE_OWNER_TEMPORAL_PIN_V1",AID,RID,INC,policy_hash,pin])
    with closing(sqlite3.connect(path)) as db,db:
        db.execute("CREATE TABLE e32_cache_owner_attempt(admission_id TEXT PRIMARY KEY,run_id TEXT,policy_digest TEXT,receipt TEXT,receipt_digest TEXT)")
        db.execute("CREATE TABLE e32_cache_owner_verify(admission_id TEXT PRIMARY KEY,payload TEXT,payload_digest TEXT)")
        db.execute("CREATE TABLE e32_cache_owner_temporal_pin(admission_id TEXT PRIMARY KEY,temporal_run_id TEXT,binding_digest TEXT)")
        db.execute("INSERT INTO e32_cache_owner_attempt VALUES(?,?,?,?,?)",(AID,RID,policy_hash,encoded(action),action_hash))
        db.execute("INSERT INTO e32_cache_owner_verify VALUES(?,?,?)",(AID,encoded(record),digest(record)))
        db.execute("INSERT INTO e32_cache_owner_temporal_pin VALUES(?,?,?)",(AID,pin,pin_hash))
    return dict(ident,classification="E32_CACHE_RECIPE_RECEIPTS_JOINED_ONLY",source_sha=SOURCE,
                resource=CACHE_RESOURCE,component_verdict="NOT_RECOVERED",production_authorized=False,
                learn_eligible=False,canonical_evidence_qualified=False,signed_installation_qualified=False,
                admission_id=AID,action_sha256=action_hash,policy_readback_sha256=policy_hash,
                temporal_history_sha256="8"*64,verify_record_sha256=digest(record),plan_sha256="6"*64,
                temporal_run_id=pin,target_id=TARGET,probe_successes=dict(baseline=5,incident=0,after=0))


class OwnerSqliteReadback(unittest.TestCase):
    def test_exact_native_pin_and_measurement_without_writes(self):
        with tempfile.TemporaryDirectory() as temporary:
            base=Path(temporary).resolve()
            path=base/"independent-cache-attempt.db"
            receipt=make_fixture(path)
            before=path.read_bytes()
            path.chmod(0o400)
            proof=durable_owner_readback(receipt,path,SOURCE,expected_temporal_run_id=PIN)
            self.assertEqual(proof["classification"],"E32_OWNER_SQLITE_REOPEN_READ_ONLY")
            self.assertEqual(proof["temporal_run_id"],PIN)
            self.assertEqual(proof["component_verdict"],"NOT_RECOVERED")
            self.assertEqual(proof["new_actions"],0)
            with self.assertRaisesRegex(ValueError,"foreign native Temporal"):
                durable_owner_readback(receipt,path,SOURCE,expected_temporal_run_id=FOREIGN_PIN)
            with self.assertRaisesRegex(ValueError,"IDs disagree"):
                durable_owner_readback({**receipt,"temporal_run_id":FOREIGN_PIN},path,SOURCE,
                                       expected_temporal_run_id=FOREIGN_PIN)
            self.assertEqual(path.read_bytes(),before)
            self.assertEqual(list(base.iterdir()),[path])


if __name__=="__main__":
    unittest.main()
