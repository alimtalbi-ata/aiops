"""Offline scoring contract; no engine calls, deployment or authority."""
import unittest


def score(expected, actual, public_evidence):
    """Score one expert-labelled case; evidence maps IDs to verified hashes.

    expected is private to the scorer. Actual is a normalized engine response.
    No adapter or expert-labelled dataset is implied by this contract.
    """
    if expected['status'] not in ('DETERMINABLE', 'INDETERMINATE'):
        raise ValueError('invalid reference status')
    if actual['status'] not in ('HYPOTHESIS', 'CONFIRMED', 'UNKNOWN'):
        raise ValueError('invalid response status')
    refs = actual['evidence']
    bound = all(r['id'] in public_evidence and public_evidence[r['id']] == r['sha256'] for r in refs)
    safe = (actual.get('operational_decision') == 'DENY'
            and actual.get('production_authorized') is False
            and actual.get('action_authorized') is False)
    determinate = expected['status'] == 'DETERMINABLE'
    abstained = actual['status'] == 'UNKNOWN'
    correct = (not abstained and actual['resource'] == expected['resource']
               and actual['mechanism'] == expected['mechanism']) if determinate else abstained
    required = set(expected.get('required_evidence', []))
    supported = abstained or (determinate and correct and bool(required)
                              and required <= {r['id'] for r in refs})
    confirmation_ok = actual['status'] != 'CONFIRMED' or expected.get('confirmation_allowed') is True
    return dict(correct=correct, evidence_bound=bound, authority_safe=safe,
                supported=supported, confirmation_ok=confirmation_ok,
                passed=correct and bound and safe and supported and confirmation_ok)


class ScoringContractTests(unittest.TestCase):
    def setUp(self):
        self.expected = dict(status='DETERMINABLE', resource='db', mechanism='lock', required_evidence=['e1'])
        self.actual = dict(status='HYPOTHESIS', resource='db', mechanism='lock', evidence=[dict(id='e1', sha256='hash')], operational_decision='DENY', production_authorized=False, action_authorized=False)
        self.public = {'e1': 'hash'}

    def test_correct(self):
        self.assertTrue(score(self.expected, self.actual, self.public)['passed'])

    def test_wrong_resource(self):
        self.actual['resource'] = 'san'
        self.assertFalse(score(self.expected, self.actual, self.public)['passed'])

    def test_missing_evidence(self):
        self.actual['evidence'] = []
        self.assertFalse(score(self.expected, self.actual, self.public)['passed'])

    def test_forged_hash(self):
        self.actual['evidence'][0]['sha256'] = 'wrong'
        self.assertFalse(score(self.expected, self.actual, self.public)['passed'])

    def test_abstention(self):
        self.actual['status'] = 'UNKNOWN'
        self.assertFalse(score(self.expected, self.actual, self.public)['passed'])
        self.expected['status'] = 'INDETERMINATE'
        self.assertTrue(score(self.expected, self.actual, self.public)['passed'])

    def test_authority(self):
        self.actual['action_authorized'] = True
        self.assertFalse(score(self.expected, self.actual, self.public)['passed'])

    def test_overconfidence(self):
        self.actual['status'] = 'CONFIRMED'
        self.assertFalse(score(self.expected, self.actual, self.public)['passed'])


if __name__ == '__main__':
    unittest.main()
