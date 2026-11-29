import unittest
from unittest.mock import Mock
from e17_worker_submission import submit_once

RUN = 'RUN-' + 'A' * 16
APPROVAL = {'receipt_id': 'HITL-' + 'a' * 32, 'receipt_sha256': 'b' * 64}
OK = {'classification': 'V3_E17_PRODUCT_WORKER_SUBMITTED', 'workflow_id': RUN,
      'run_id': RUN, 'executor': 'temporal', 'production_authorized': False}

class SubmissionTests(unittest.TestCase):
    def test_exact_submission(self):
        post = Mock(return_value=(200, OK))
        result = submit_once(post, RUN, APPROVAL)
        post.assert_called_once_with('worker', 815, '/api/v3/lab/e17/start/' + RUN, APPROVAL)
        self.assertEqual(result['state'], 'SUBMITTED')
        self.assertEqual(result['verification'], 'UNKNOWN')
        self.assertFalse(result['automatic_retry'])
        self.assertFalse(result['production_authorized'])
        self.assertEqual(result['operational_decision'], 'DENY')

    def test_invalid_inputs_never_send(self):
        for run, approval in [('bad', APPROVAL), (RUN, {}), (RUN, {**APPROVAL, 'command': 'other'}),
                              (RUN, {**APPROVAL, 'receipt_id': 'bad'}),
                              (RUN, {**APPROVAL, 'receipt_sha256': 'bad'}), (RUN, None)]:
            with self.subTest(run=run, approval=approval):
                post = Mock()
                with self.assertRaises(ValueError):
                    submit_once(post, run, approval)
                post.assert_not_called()

    def test_non_success_or_invalid_response_unknown(self):
        cases = [(401, OK), (409, OK), (422, OK), (503, OK), (200, None),
                 (200, {**OK, 'production_authorized': True}),
                 (200, {**OK, 'production_authorized': 0}),
                 (200, {**OK, 'workflow_id': 'RUN-' + 'B'*16}),
                 (200, {**OK, 'run_id': 'RUN-' + 'B'*16}),
                 (200, {**OK, 'executor': 'other'}), (200, {**OK, 'extra': True}),
                 (200, {'classification': OK['classification']}), (200.0, OK)]
        for response in cases:
            with self.subTest(response=response):
                post = Mock(return_value=response)
                result = submit_once(post, RUN, APPROVAL)
                self.assertEqual(result['state'], 'UNKNOWN')
                self.assertEqual(result['verification'], 'UNKNOWN')
                self.assertFalse(result['automatic_retry'])
                post.assert_called_once()

    def test_timeout_unknown_no_retry(self):
        post = Mock(side_effect=TimeoutError('private upstream detail'))
        result = submit_once(post, RUN, APPROVAL)
        self.assertEqual(result['state'], 'UNKNOWN')
        self.assertNotIn('private upstream detail', str(result))
        post.assert_called_once()

if __name__ == '__main__':
    unittest.main()
