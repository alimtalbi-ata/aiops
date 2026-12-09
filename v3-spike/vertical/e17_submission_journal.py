"""Durable one-attempt admission in the existing private LAB SQLite database.

Not a HITL authorization or execution fence after rollback/restore. Only a trusted
server owning the target and freshly checked scoped approval may call submit.
The product Worker and target must still enforce their independent guards.
"""
from contextlib import closing
import re

from e17_worker_submission import submit_once


class SubmissionJournal:
    def __init__(self, clock):
        self.clock = clock
        with closing(clock.connect()) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS e17_submission_attempts (
                run_id TEXT PRIMARY KEY NOT NULL, receipt_id TEXT UNIQUE NOT NULL,
                receipt_sha256 TEXT NOT NULL, state TEXT NOT NULL
                CHECK(state IN ('UNKNOWN','SUBMITTED')))""")

    @staticmethod
    def _binding(run_id, approval):
        if (type(run_id) is not str or not re.fullmatch(r'RUN-[A-F0-9]{16}', run_id)
                or type(approval) is not dict or set(approval) != {'receipt_id', 'receipt_sha256'}
                or type(approval['receipt_id']) is not str
                or not re.fullmatch(r'HITL-[a-f0-9]{32}', approval['receipt_id'])
                or type(approval['receipt_sha256']) is not str
                or not re.fullmatch(r'[a-f0-9]{64}', approval['receipt_sha256'])):
            raise ValueError('invalid submission binding')
        return run_id, approval['receipt_id'], approval['receipt_sha256']

    @staticmethod
    def _view(run_id, state, disposition):
        return {'classification': 'SYNTHETIC_E17_SUBMISSION_JOURNAL', 'run_id': run_id,
                'state': state, 'disposition': disposition, 'verification': 'UNKNOWN',
                'operational_decision': 'DENY', 'production_authorized': False,
                'automatic_retry': False}

    def submit(self, post, run_id, approval, *, recheck=None):
        binding = self._binding(run_id, approval)
        if recheck is not None and (not callable(recheck) or recheck() is not True):
            raise PermissionError('submission recheck refused')
        with closing(self.clock.connect()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            rows = db.execute('SELECT run_id,receipt_id,receipt_sha256,state '
                              'FROM e17_submission_attempts WHERE run_id=? OR receipt_id=?',
                              binding[:2]).fetchall()
            if rows:
                if len(rows) != 1 or tuple(rows[0][:3]) != binding:
                    raise ValueError('conflicting submission identity')
                return self._view(run_id, rows[0][3], 'ALREADY_ATTEMPTED')
            db.execute("INSERT INTO e17_submission_attempts VALUES (?,?,?,'UNKNOWN')", binding)
        # UNKNOWN is committed BEFORE any network call. Crash or uncertainty
        # permanently consumes this admission; independent readback is required.
        result = submit_once(post, run_id, {'receipt_id': binding[1], 'receipt_sha256': binding[2]})
        if result['state'] == 'SUBMITTED':
            with closing(self.clock.connect()) as db, db:
                cursor = db.execute("UPDATE e17_submission_attempts SET state='SUBMITTED' "
                                    "WHERE run_id=? AND receipt_id=? AND receipt_sha256=? AND state='UNKNOWN'",
                                    binding)
                if cursor.rowcount != 1:
                    raise RuntimeError('submission journal changed; reconcile independently')
        return self._view(run_id, result['state'], 'ATTEMPTED')
