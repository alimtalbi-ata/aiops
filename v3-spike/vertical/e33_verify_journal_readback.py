"""Read the E33 attempt journal independently; never create or change a row."""
from contextlib import closing, contextmanager
import json
import os
from pathlib import Path
import re
import sqlite3
import stat

from e33_verify_measurement import bind, is_hex
from lab_enterprise_component_proxies import digest, require

MAX_BYTES = 65536


def unique_pairs(items):
    result = {}
    for key, value in items:
        require(key not in result, "duplicate journal payload key")
        result[key] = value
    return result


@contextmanager
def open_private_journal(journal):
    """Use a trusted private path, open existing bytes without writing."""
    journal = Path(journal)
    info = journal.lstat()
    parent = journal.parent.stat()
    require(journal.is_absolute() and journal.resolve(strict=True) == journal
            and stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_uid == os.getuid()
            and not (info.st_mode & 0o022) and parent.st_uid == os.getuid()
            and (parent.st_mode & 0o777) == 0o700, "private journal required")
    with closing(sqlite3.connect(journal.as_uri() + "?mode=ro", uri=True, timeout=1)) as db:
        db.execute("PRAGMA query_only=ON")
        yield db


def read_completed_hash(journal, *, run_id, target_id, admission_id):
    """The owner must supply the independently configured private journal path."""
    require(type(run_id) is str and re.fullmatch(r"RUN-[A-F0-9]{16}", run_id) is not None
            and is_hex(target_id, 32) and type(admission_id) is str
            and re.fullmatch(r"LAB-[a-f0-9]{32}", admission_id) is not None,
            "exact Run, target and admission required")
    with open_private_journal(journal) as db:
        row = db.execute(
            """SELECT CAST(payload AS BLOB), payload_hash FROM n8n_e33_action_attempts
               WHERE run_id=? AND target_id=? AND admission_id=? AND state='COMPLETED'
                 AND length(CAST(payload AS BLOB)) BETWEEN 1 AND ?""",
            (run_id, target_id, admission_id, MAX_BYTES),
        ).fetchone()
    require(row is not None and type(row[0]) is bytes and is_hex(row[1], 64),
            "completed persisted action not available")
    raw, expected = row
    payload = json.loads(raw, object_pairs_hook=unique_pairs)
    require(type(payload) is dict and digest(payload) == expected
            and type(payload.get("args")) is dict and payload["args"].get("admission_id") == admission_id
            and type(payload.get("binding")) is dict and payload["binding"].get("run_id") == run_id
            and type(payload["binding"].get("lab_action")) is dict
            and payload["binding"]["lab_action"].get("target_id") == target_id,
            "persisted action payload mismatch")
    return expected


def bind_from_journal(result, *, journal, run_id, target_id, admission_id, temporal_run_id):
    """Validate measurements using the durable action hash, not a workflow claim."""
    action_sha = read_completed_hash(journal, run_id=run_id, target_id=target_id,
                                     admission_id=admission_id)
    proof = bind(result, run_id=run_id, target_id=target_id, temporal_run_id=temporal_run_id,
                 persisted_action_sha256=action_sha)
    require(proof["admission_id"] == admission_id, "foreign admission")
    return proof
