"""Durable attempt fence for the synthetic E32 cache owner.

This journal grants no action. The caller must independently read Policy, then
recheck the live owner and deadline after reserve() and before any fixture effect.
A crash after reservation is terminal; no expiry, reset or automatic retry.
"""
from contextlib import closing
from hashlib import sha256
import json
import sqlite3
from pathlib import Path

from worker.v3_autonomous_contract import (
    match, require, validate_dependency_consumption, validate_dependency_result,
)

CACHE = "CACHE_CONNECTION_FAILURE"
_TABLE = "e32_cache_owner_attempt"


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

    def reserve(self, run, args, consumed, prepared):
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
        result = json.loads(row[0])
        require(type(result) is dict and result.get("admission_id") == admission_id
                and type(result.get("binding")) is dict
                and result["binding"].get("run_id") == row[2]
                and result.get("policy_readback_sha256") == row[3]
                and result.get("status") == "FIXTURE_ACTION_COMPLETED"
                and result.get("production_authorized") is False
                and result.get("executed_on_host") is False
                and result.get("worker_action_verified") is False
                and result.get("learn_eligible") is False)
        return result
