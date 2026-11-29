import copy
import hashlib
import json
from datetime import datetime, timedelta, timezone
import unittest
from unittest.mock import Mock

from e17_scoped_submission import ScopedSubmission
from test_e17_submission_journal import Clock, RUN, APP, OK
from e17_submission_journal import SubmissionJournal
import tempfile
from pathlib import Path


class ScopedTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        clock = Clock(Path(temp.name) / 'lab.sqlite3')
        self.journal = SubmissionJournal(clock)
        self.gate = Mock(clock=clock)
        self.gate.action_scope.side_effect = lambda value: value
        self.gate.binding.side_effect = lambda *args: hashlib.sha256(json.dumps(args, sort_keys=True).encode()).hexdigest()
        self.ctx = {'run_id': RUN, 'incident_id': 'INC-CI-INGEST-'+'a'*32, 'mode': 'DEMO',
                    'evidence': [{'evidence_id':'EVD-1','payload_hash':'b'*64}],
                    'lab_action': {'action':'RESET_LAB_HTTP_DELAY','resource':'NODE-CI-ROOT','target_id':'c'*32}}
        self.lookup = Mock(side_effect=lambda run: copy.deepcopy(self.ctx))
        self.policy = Mock(return_value={'policy_decision':'SIMULATE','simulation_only':True,
                                        'operational_decision':'DENY','executed_on_host':False,'production_authorized':False})
        self.post = Mock(return_value=(200, OK))
        self.service = ScopedSubmission(self.gate, self.journal, self.lookup, self.policy, self.post)
        binding = self.gate.binding(self.ctx['incident_id'], RUN, self.ctx['evidence'])
        self.record = {'receipt_id': APP['receipt_id'], 'decision':'SIMULATE_ONLY', 'run_id': RUN,
                       'incident_id':self.ctx['incident_id'], 'lab_action':copy.deepcopy(self.ctx['lab_action']),
                       'context_sha256':binding,'evaluated_context_sha256':binding,
                       'recorded_at':datetime.now(timezone.utc).isoformat()}
        self.gate.read_receipt.side_effect = lambda rid: {'record':copy.deepcopy(self.record),'receipt_sha256':APP['receipt_sha256']}

    def test_availability_is_read_only_and_attempt_blocks(self):
        result=self.service.availability(RUN)
        self.assertEqual(result['state'],'AVAILABLE')
        self.assertEqual(result['incident_id'],self.ctx['incident_id'])
        self.policy.assert_not_called()
        self.gate.request.assert_not_called()
        self.post.assert_not_called()
        self.service.submit(RUN,APP)
        self.policy.reset_mock()
        self.assertEqual(self.service.availability(RUN)['state'],'ALREADY_ATTEMPTED')
        self.policy.assert_not_called()
        self.post.assert_called_once()

    def test_request_and_decide_do_not_submit(self):
        self.service.request(RUN)
        self.gate.request.assert_called_once_with(self.ctx['incident_id'], RUN, self.ctx['evidence'], lab_action=self.ctx['lab_action'])
        self.service.decide(RUN, 'request', True)
        self.gate.decide.assert_called_once_with('request', self.ctx['incident_id'], RUN, self.ctx['evidence'], True, lab_action=self.ctx['lab_action'])
        self.post.assert_not_called()
        with self.assertRaises(ValueError):
            self.service.decide(RUN, 'request', 1)

    def test_exact_receipt_submits_once(self):
        self.assertEqual(self.service.submit(RUN, APP)['state'], 'SUBMITTED')
        self.assertEqual(self.service.submit(RUN, APP)['disposition'], 'ALREADY_ATTEMPTED')
        self.post.assert_called_once()
        self.gate.reserve_lab_action.assert_not_called()

    def test_changed_evidence_target_or_mode(self):
        original = copy.deepcopy(self.ctx)
        for field, value in [('evidence',[{'evidence_id':'EVD-2','payload_hash':'a'*64}]),
                             ('lab_action',{**original['lab_action'],'target_id':'d'*32}), ('mode','LIVE'),
                             ('incident_id','INC-CI-INGEST-'+'d'*32)]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.ctx = {**original, field:value}
                self.service.submit(RUN, APP)
        self.post.assert_not_called()

    def test_invalid_receipts_never_send(self):
        original = copy.deepcopy(self.record)
        for field, value in [('decision','DENY'), ('lab_action',None), ('run_id','RUN-'+'B'*16),
                             ('context_sha256','bad'), ('evaluated_context_sha256','bad'),
                             ('receipt_id','HITL-'+'d'*32),
                             ('recorded_at',(datetime.now(timezone.utc)-timedelta(seconds=301)).isoformat()),
                             ('recorded_at',(datetime.now(timezone.utc)+timedelta(seconds=60)).isoformat())]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.record = {**original,field:value}
                self.service.submit(RUN, APP)
        self.record = original
        with self.assertRaises(ValueError):
            self.service.submit(RUN, {**APP,'receipt_sha256':'d'*64})
        self.post.assert_not_called()

    def test_policy_denied_or_unavailable(self):
        self.policy.return_value = {**self.policy.return_value,'production_authorized':0}
        with self.assertRaises(ValueError):
            self.service.submit(RUN, APP)
        self.policy.side_effect = TimeoutError()
        with self.assertRaises(TimeoutError):
            self.service.submit(RUN, APP)
        self.post.assert_not_called()

    def test_mismatched_clock_refused(self):
        with self.assertRaises(ValueError):
            ScopedSubmission(Mock(clock=object()), self.journal, self.lookup, self.policy, self.post)

if __name__ == '__main__':
    unittest.main()
