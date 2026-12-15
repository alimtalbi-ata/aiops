"""Durable attempt fence for the synthetic E32 cache owner.

This journal grants no action. The caller must independently read Policy, then
recheck the live owner and deadline after reserve() and before any fixture effect.
A crash after reservation is terminal; no expiry, reset or automatic retry.
"""
from contextlib import closing
from hashlib import sha256
import json
import sqlite3
from datetime import datetime, timezone
import time
from pathlib import Path

from worker.v3_autonomous_contract import (
    match, require, validate_dependency_consumption, validate_dependency_result,
)

from worker.v3_e32_policy_transport import TEMPORAL_RUN_ID

CACHE = "CACHE_CONNECTION_FAILURE"
_TABLE = "e32_cache_owner_attempt"
_VERIFY_TABLE = "e32_cache_owner_verify"
_PIN_TABLE = "e32_cache_owner_temporal_pin"


def _encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _digest(encoded):
    return sha256(encoded.encode()).hexdigest()


class CacheOwnerAttempts:
    """One attempt per canonical Run, regardless of how many grants are issued."""

    def __init__(self, path):
        self._path = Path(path).absolute()

    def _connect(self):
        return sqlite3.connect(self._path)

    def reserve(self, run, args, consumed, prepared, *, temporal_run_id=None):
        require(temporal_run_id is None or match(temporal_run_id, TEMPORAL_RUN_ID))
        validate_dependency_consumption(run, args, consumed, prepared, CACHE)
        try:
            with closing(self._connect()) as db, db:
                db.execute("PRAGMA synchronous=FULL")
                db.execute("BEGIN IMMEDIATE")
                db.execute(f"""CREATE TABLE IF NOT EXISTS {_TABLE} (
                    admission_id TEXT PRIMARY KEY NOT NULL,
                    run_id TEXT NOT NULL UNIQUE,
                    policy_digest TEXT NOT NULL,
                    receipt TEXT,
                    receipt_digest TEXT,
                    CHECK ((receipt IS NULL) = (receipt_digest IS NULL))
                )""")
                db.execute(f"INSERT INTO {_TABLE} (admission_id, run_id, policy_digest) VALUES (?, ?, ?)",
                           (args["admission_id"], run["run_id"], _digest(_encode(consumed))))
                if temporal_run_id is not None:
                    db.execute(f"""CREATE TABLE IF NOT EXISTS {_PIN_TABLE} (
                        admission_id TEXT PRIMARY KEY NOT NULL,
                        temporal_run_id TEXT UNIQUE NOT NULL,
                        binding_digest TEXT NOT NULL)""")
                    binding_digest = _pin_digest(args["admission_id"], run["run_id"],
                        run["incident_id"], _digest(_encode(consumed)), temporal_run_id)
                    db.execute(f"INSERT INTO {_PIN_TABLE} VALUES (?, ?, ?)",
                               (args["admission_id"], temporal_run_id, binding_digest))
        except sqlite3.IntegrityError as exc:
            raise ValueError("E32 cache attempt already reserved") from exc

    def complete(self, run, args, consumed, prepared, result):
        validate_dependency_result(result, run, args, consumed, prepared, CACHE)
        encoded = _encode(result)
        with closing(self._connect()) as db, db:
            db.execute("PRAGMA synchronous=FULL")
            cursor = db.execute(f"""UPDATE {_TABLE} SET receipt=?, receipt_digest=?
                WHERE admission_id=? AND run_id=? AND policy_digest=? AND receipt IS NULL""",
                (encoded, _digest(encoded), args["admission_id"], run["run_id"],
                 _digest(_encode(consumed))))
            require(cursor.rowcount == 1)
        return self.read_completed(args["admission_id"])

    def read_completed(self, admission_id):
        require(match(admission_id, r"LAB-[a-f0-9]{32}"))
        require(self._path.is_file())
        with closing(sqlite3.connect(self._path.as_uri() + "?mode=ro", uri=True)) as db:
            db.execute("PRAGMA query_only=ON")
            table = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                               (_TABLE,)).fetchone()
            require(table is not None)
            row = db.execute(f"SELECT receipt, receipt_digest, run_id, policy_digest FROM {_TABLE} "
                             "WHERE admission_id=?", (admission_id,)).fetchone()
        require(row is not None and type(row[0]) is str and _digest(row[0]) == row[1])
        return _completed_scope(row[0], admission_id, row[2], row[3])

    def store_verify(self, witness, verification):
        """One immutable observation, linked under the write lock to the action."""
        from dependency_cache_owner_verify import CompletionWitness
        require(type(witness) is CompletionWitness
                and verification["admission_id"] == witness.admission_id
                and verification["action_receipt_sha256"] == witness.receipt_sha256
                and verification["run_id"] == witness.prepared["run_id"])
        record = {"classification":"SYNTHETIC_E32_LOCAL_VERIFY_RECORD",
                  "recorded_at":datetime.now(timezone.utc).isoformat(),
                  "verification":verification,"production_authorized":False,"learn_eligible":False}
        encoded = _encode(record)
        with closing(self._connect()) as db, db:
            db.execute("PRAGMA synchronous=FULL")
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(f"SELECT receipt, receipt_digest, run_id FROM {_TABLE} WHERE admission_id=?",
                             (witness.admission_id,)).fetchone()
            require(row is not None and type(row[0]) is str and _digest(row[0]) == row[1])
            _verify_scope(record, json.loads(row[0]), row[1], row[2])
            require(0 <= time.monotonic_ns() - witness.completed_ns <= 60*10**9)
            db.execute(f"""CREATE TABLE IF NOT EXISTS {_VERIFY_TABLE} (
                    admission_id TEXT PRIMARY KEY NOT NULL,
                    payload TEXT NOT NULL, payload_digest TEXT NOT NULL)""")
            require(db.execute(f"INSERT OR IGNORE INTO {_VERIFY_TABLE} VALUES (?, ?, ?)",
                               (witness.admission_id, encoded, _digest(encoded))).rowcount == 1)
            require(0 <= time.monotonic_ns() - witness.completed_ns <= 60*10**9)
        return self.read_verify(witness.admission_id)

    def read_verify(self, admission_id):
        """Read stored evidence without probing or reauthorizing any action."""
        return self._read_verify_join(admission_id)[1]

    def read_verified_pair(self, admission_id, *, run_id, incident_id, expected_action_sha256,
                           require_temporal_pin=False):
        """Read the action and stored measurement from one owner SQLite snapshot.

        Identifiers are taken from the calling server job; this does not attest
        an installation or read any Core, Policy or Temporal state.
        """
        require(match(run_id, r"RUN-[A-F0-9]{16}")
                and type(incident_id) is str and 0 < len(incident_id) <= 128
                and match(expected_action_sha256, r"[a-f0-9]{64}"))
        require(type(require_temporal_pin) is bool)
        readback = self._read_verify_join(admission_id, require_temporal_pin=require_temporal_pin)
        action, saved = readback[:2]
        require(action["binding"]["run_id"] == run_id
                and action["binding"]["incident_id"] == incident_id
                and saved["record"]["verification"]["action_receipt_sha256"] == expected_action_sha256)
        return readback

    def _read_verify_join(self, admission_id, *, require_temporal_pin=False):
        require(match(admission_id, r"LAB-[a-f0-9]{32}") and self._path.is_file())
        with closing(sqlite3.connect(self._path.as_uri() + "?mode=ro", uri=True)) as db:
            db.execute("PRAGMA query_only=ON")
            require(db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                               (_VERIFY_TABLE,)).fetchone() is not None)
            columns = join = ""
            if require_temporal_pin:
                require(db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                                   (_PIN_TABLE,)).fetchone() is not None)
                columns = ", t.temporal_run_id, t.binding_digest"
                join = f" JOIN {_PIN_TABLE} t USING (admission_id)"
            row = db.execute(f"""SELECT v.payload, v.payload_digest, a.receipt, a.receipt_digest, a.run_id, a.policy_digest{columns}
                FROM {_VERIFY_TABLE} v JOIN {_TABLE} a USING (admission_id){join} WHERE v.admission_id=?""",
                (admission_id,)).fetchone()
        require(row is not None and type(row[0]) is str and _digest(row[0]) == row[1]
                and type(row[2]) is str and _digest(row[2]) == row[3])
        record = json.loads(row[0])
        action = _completed_scope(row[2], admission_id, row[4], row[5])
        _verify_scope(record, action, row[3], row[4])
        saved = {"record":record,"record_sha256":row[1]}
        if require_temporal_pin:
            require(match(row[6], TEMPORAL_RUN_ID)
                    and row[7] == _pin_digest(admission_id, row[4], action["binding"]["incident_id"], row[5], row[6]))
            return action, saved, row[6]
        return action, saved


def _pin_digest(admission_id, run_id, incident_id, policy_digest, temporal_run_id):
    return _digest(_encode(["E32_CACHE_OWNER_TEMPORAL_PIN_V1", admission_id, run_id,
                           incident_id, policy_digest, temporal_run_id]))


def _completed_scope(encoded, admission_id, run_id, policy_digest):
    result = json.loads(encoded)
    require(type(result) is dict and result.get("admission_id") == admission_id
            and type(result.get("binding")) is dict
            and result["binding"].get("run_id") == run_id
            and result.get("policy_readback_sha256") == policy_digest
            and result.get("status") == "FIXTURE_ACTION_COMPLETED"
            and result.get("production_authorized") is False
            and result.get("executed_on_host") is False
            and result.get("worker_action_verified") is False
            and result.get("learn_eligible") is False)
    return result


def _verify_scope(record, action, receipt_digest, run_id):
    from lab_service_dependency_fixtures import verify_component
    verification = record["verification"]
    binding = action["binding"]
    require(record["classification"] == "SYNTHETIC_E32_LOCAL_VERIFY_RECORD"
            and record["production_authorized"] is False and record["learn_eligible"] is False
            and verification["classification"] == "SYNTHETIC_E32_LOCAL_FIXTURE_VERIFY"
            and verification["incident_type"] == binding["incident_type"] == CACHE
            and verification["run_id"] == binding["run_id"] == run_id
            and verification["incident_id"] == binding["incident_id"]
            and verification["review_id"] == binding["review_id"]
            and verification["admission_id"] == action["admission_id"]
            and verification["target_id"] == binding["lab_action"]["target_id"]
            and verification["observation_sha256"] == binding["observation_sha256"]
            and verification["action_receipt_sha256"] == receipt_digest
            and verification["fresh_post_action_observation"] is True
            and all(verification[k] is False for k in ("production_authorized","action_authorized",
                "worker_action_verified","causality_established","learn_eligible"))
            and verification["operational_decision"] == "DENY")
    measured = verification["measurements"]
    require(verify_component(CACHE, measured["baseline"], measured["incident"], measured["after"])
            == verification["component_verdict"])
    recorded, completed = (datetime.fromisoformat(v) for v in (record["recorded_at"],action["completed_at"]))
    require(recorded.utcoffset() == completed.utcoffset() == timezone.utc.utcoffset(None)
            and 0 <= (recorded-completed).total_seconds() <= 60)
