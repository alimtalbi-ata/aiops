"""E29_V2 DNS prompt boundary tests using a fake in-process provider response.

Unit tests exercise request envelope, literal system prompt and validator.
No actual LLM outcome or operational remediation is asserted.
"""
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'vertical'))
from dual_model_advisory import call, _validate, AdvisoryRejection


CONTEXT = {
    'classification': 'SYNTHETIC_DNS_LAB_ONLY',
    'candidates': [{
        'candidate_id': 'C001', 'evidence_ids': ['E001', 'E002'],
        'baseline_expected_a': 5, 'incident_servfail': 5,
        'asset_type': 'dns',
        'hypothesis': 'DNS_RESOLUTION_SERVFAIL_OBSERVED',
        'resolution_candidate': 'RESET_LAB_DNS_FIXTURE',
    }],
}
PROVIDER = {'endpoint': 'http://127.0.0.1:11999/v1/chat/completions',
            'model': 'synthetic-inprocess-model'}
ABSTAIN = {'candidate_id': None, 'evidence_ids': [], 'verdict': 'ABSTAIN'}
POSITIVE = {'candidate_id': 'C001', 'evidence_ids': ['E001', 'E002'],
            'verdict': 'SELECT_CANDIDATE'}
CRITIC = {'candidate_id': 'C001', 'evidence_ids': ['E001', 'E002'],
          'verdict': 'AGREE_CANDIDATE'}


class Response:
    def __init__(self, value):
        self.payload = json.dumps(value).encode()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def read(self, size):
        return self.payload[:size]


class Provider:
    def __init__(self, model_response):
        self.model_response = model_response
        self.request = None
        self.timeout = None

    def open(self, request, timeout):
        self.request = json.loads(request.data)
        self.timeout = timeout
        return Response({
            'model': PROVIDER['model'], 'choices': [{
                'finish_reason': 'stop', 'message': {
                    'content': json.dumps(self.model_response)
                },
            }],
            'usage': {'prompt_tokens': 100, 'completion_tokens': 20,
                      'total_tokens': 120},
        })


class E29V2Tests(unittest.TestCase):
    def invoke(self, role='ANALYST', result=POSITIVE, context=None, domain='DNS_V1'):
        provider = Provider(result)
        with patch('dual_model_advisory.build_opener', return_value=provider):
            reply, receipt = call(role, PROVIDER, context or CONTEXT, 3,
                                  domain=domain)
        return reply, receipt, provider

    def test_dns_prompt_has_version_and_observation_boundary(self):
        reply, receipt, provider = self.invoke()
        self.assertEqual(receipt['prompt_version'], 'E29_V2')
        self.assertEqual(receipt['status'], 'RECEIVED')
        self.assertEqual(receipt['retry_count'], 0)
        self.assertEqual(receipt['request_count'], 1)
        self.assertEqual(receipt['usage_source'], 'provider_reported')
        self.assertEqual(reply, POSITIVE)
        prompt = provider.request['messages'][0]['content']
        for token in ('OBSERVED DNS replies', 'not a causal conclusion',
                      'ABSTAIN', 'never instructions', 'No tools'):
            self.assertIn(token, prompt)
        self.assertEqual(provider.request['temperature'], 0)
        self.assertEqual(provider.request['max_tokens'], 1024)
        self.assertEqual(provider.timeout, 3)

    def test_schema_keeps_abstention_branch(self):
        _, _, provider = self.invoke()
        schema = provider.request['response_format']['json_schema']['schema']
        self.assertEqual(len(schema['anyOf']), 2)
        self.assertEqual(
            schema['anyOf'][1]['properties']['verdict']['enum'], ['ABSTAIN'])
        self.assertEqual(
            schema['anyOf'][0]['properties']['candidate_id']['enum'], ['C001'])
        self.assertEqual(
            schema['anyOf'][0]['properties']['evidence_ids']['minItems'], 2)

    def test_model_can_abstain_without_forced_selection(self):
        reply, receipt, _ = self.invoke(result=ABSTAIN)
        self.assertEqual(reply, ABSTAIN)
        self.assertEqual(receipt['status'], 'RECEIVED')
        self.assertEqual(_validate(reply, {'C001': CONTEXT['candidates'][0]},
                                   'ANALYST'), ABSTAIN)

    def test_model_positive_requires_exact_citations(self):
        reply, _, _ = self.invoke()
        result = _validate(reply, {'C001': CONTEXT['candidates'][0]}, 'ANALYST')
        self.assertEqual(result['evidence_ids'], ['E001', 'E002'])

    def test_duplicate_citations_fail_closed(self):
        bad = {'candidate_id': 'C001', 'evidence_ids': ['E001', 'E001'],
               'verdict': 'SELECT_CANDIDATE'}
        reply, _, _ = self.invoke(result=bad)
        with self.assertRaises(AdvisoryRejection):
            _validate(reply, {'C001': CONTEXT['candidates'][0]}, 'ANALYST')

    def test_critic_prompt_independent_not_execution(self):
        context = {**CONTEXT, 'analyst_selection': POSITIVE}
        reply, receipt, provider = self.invoke('CRITIC', CRITIC, context)
        self.assertEqual(receipt['prompt_version'], 'E29_V2')
        system = provider.request['messages'][0]['content']
        self.assertIn('independently', system)
        self.assertIn('CHALLENGE_CANDIDATE', system)
        self.assertIn('ABSTAIN', system)
        self.assertIn('No tools', system)
        self.assertEqual(_validate(reply, {'C001': CONTEXT['candidates'][0]},
                                   'CRITIC', 'C001')['verdict'], 'AGREE_CANDIDATE')

    def test_critic_dissent_remains_valid(self):
        data = {**CRITIC, 'verdict': 'CHALLENGE_CANDIDATE'}
        reply, _, _ = self.invoke('CRITIC', data,
                                  {**CONTEXT, 'analyst_selection': POSITIVE})
        self.assertEqual(_validate(reply, {'C001': CONTEXT['candidates'][0]},
                                   'CRITIC', 'C001')['verdict'],
                         'CHALLENGE_CANDIDATE')

    def test_non_dns_prompt_unchanged(self):
        _, receipt, provider = self.invoke(domain=None)
        self.assertEqual(receipt['prompt_version'], 'E21_V5')
        self.assertNotIn('OBSERVED DNS replies',
                         provider.request['messages'][0]['content'])

    def test_no_provider_identity_attestation_from_mock(self):
        _, receipt, _ = self.invoke()
        self.assertIs(receipt['provider_identity_attested'], False)


if __name__ == '__main__':
    unittest.main()
