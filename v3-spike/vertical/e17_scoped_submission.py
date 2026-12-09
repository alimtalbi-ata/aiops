"""Internal E17 operator adapter; not an HTTP endpoint or execution authority.

The LAB owner supplies a live, server-resolved target/context, the target's
DurableApprovalGate, its submission journal and the existing Policy transport.
The target must independently revalidate/reserve at execution time.
"""
from datetime import datetime, timezone
import hmac
import re


class ScopedSubmission:
    def __init__(self, gate, journal, lookup, check_policy, post):
        if gate.clock is not journal.clock:
            raise ValueError('shared LAB clock required')
        self.gate, self.journal = gate, journal
        self.lookup, self.check_policy, self.post = lookup, check_policy, post

    def _context(self, run_id, *, check_policy=True):
        if type(run_id) is not str or not re.fullmatch(r'RUN-[A-F0-9]{16}', run_id):
            raise ValueError('invalid run')
        ctx = self.lookup(run_id)
        if (type(ctx) is not dict or set(ctx) != {'run_id','incident_id','mode','evidence','lab_action'}
                or ctx['run_id'] != run_id or ctx['mode'] != 'DEMO'
                or type(ctx['incident_id']) is not str
                or not re.fullmatch(r'INC-CI-INGEST-[a-f0-9]{32}', ctx['incident_id'])
                or type(ctx['evidence']) is not list or not 1 <= len(ctx['evidence']) <= 20):
            raise ValueError('unverified LAB context')
        scope = self.gate.action_scope(ctx['lab_action'])
        if scope is None:
            raise ValueError('target scope required')
        args = (ctx['incident_id'], run_id, ctx['evidence'])
        binding = self.gate.binding(*args)
        if not check_policy:
            return args, scope, binding
        policy = self.check_policy(len(ctx['evidence']))
        if (type(policy) is not dict or set(policy) != {'policy_decision','simulation_only','operational_decision','executed_on_host','production_authorized'}
                or policy['policy_decision'] != 'SIMULATE' or policy['simulation_only'] is not True
                or policy['operational_decision'] != 'DENY' or policy['executed_on_host'] is not False
                or policy['production_authorized'] is not False):
            raise ValueError('simulation policy required')
        return args, scope, binding

    def availability(self, run_id):
        """Read-only context and journal projection; not a Policy decision."""
        from contextlib import closing
        args, _, _ = self._context(run_id, check_policy=False)
        with closing(self.journal.clock.connect()) as db:
            row = db.execute('SELECT state FROM e17_submission_attempts WHERE run_id=?', (run_id,)).fetchone()
        return {'run_id':run_id,'incident_id':args[0],
                'state':'AVAILABLE' if row is None else 'ALREADY_ATTEMPTED',
                'operational_decision':'DENY','production_authorized':False}

    def request(self, run_id):
        args, scope, _ = self._context(run_id)
        return self.gate.request(*args, lab_action=scope)

    def decide(self, run_id, request_id, approved):
        if type(approved) is not bool:
            raise ValueError('explicit boolean decision required')
        args, scope, _ = self._context(run_id)
        return self.gate.decide(request_id, *args, approved, lab_action=scope)

    def submit(self, run_id, approval):
        # Validate before reading or mutating durable state.
        _, receipt_id, digest = self.journal._binding(run_id, approval)
        args, scope, binding = self._context(run_id)
        receipt = self.gate.read_receipt(receipt_id)
        record = receipt['record']
        age = (datetime.now(timezone.utc) - datetime.fromisoformat(record['recorded_at'])).total_seconds()
        if (getattr(self.gate, 'require_named', False) is True or 'named_actor' in record or 'decision_permission' in record
                or not hmac.compare_digest(receipt['receipt_sha256'], digest)
                or record.get('receipt_id') != receipt_id or record.get('decision') != 'SIMULATE_ONLY'
                or record.get('incident_id') != args[0] or record.get('run_id') != run_id
                or record.get('lab_action') != scope or record.get('context_sha256') != binding
                or record.get('evaluated_context_sha256') != binding or not 0 <= age <= 300):
            raise ValueError('scoped receipt not admissible')
        # Do NOT reserve target here: its independent execution guard owns that
        # reservation. No browser-supplied scope or automatic retry is accepted.
        return self.journal.submit(self.post, run_id, {'receipt_id': receipt_id, 'receipt_sha256': digest})
