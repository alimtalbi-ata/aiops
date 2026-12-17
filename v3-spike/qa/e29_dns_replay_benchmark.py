"""Bounded read-only E29 DNS model replay from an immutable historical diagnostic.

This never re-runs Core/measurement, Policy, HITL, Temporal, Worker or Verify.
The GitHub E28 historical fixture must not be presented as a fresh runtime run.
"""
import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys

SOURCE_CLASS = 'V3_DNS_REAL_MODEL_REVIEW'
RESULT_CLASS = 'SYNTHETIC_DNS_HISTORICAL_DIAGNOSTIC_MODEL_REPLAY'
# Fixed historical fixture: GitHub Actions 46301848198 / artifact 15326293709.
# The canonical digest detects substitution after this fixture was recorded;
# it is NOT a digital signature or an attestation of GitHub artifact origin.
HISTORICAL_SOURCE_SHA = 'c28d5ce6d909144a832e528bc4ada01e9ef44825'
HISTORICAL_ARTIFACT_ID = 15326293709
HISTORICAL_CANONICAL_SHA256 = '867b7c7dfdb764ef3773aae11b9aba83b35e029b4c54955068907d0b7a9b153c'
HISTORICAL_DIAGNOSTIC_SHA256 = '71349548d6ae32421d9eba43a4eca83ff586ecb23b5ddda8fb87e7f4063c8a3e'
HISTORICAL_RUN_ID = 'RUN-1E846874E60CF006'
HISTORICAL_INCIDENT_ID = 'INC-CI-INGEST-c04f32df6fe8a70ab123284825104af8'


def canonical_hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'),
                                     ensure_ascii=True, allow_nan=False).encode('ascii')).hexdigest()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def load_source(path):
    with open(path, 'rb') as stream:
        blob = stream.read(1024 * 1024 + 1)
    require(len(blob) <= 1024 * 1024, 'bounded input exceeded')
    try:
        source = json.loads(blob)
    except (ValueError, UnicodeDecodeError) as exc:
        raise ValueError('invalid JSON') from exc
    require(isinstance(source, dict) and source.get('classification') == SOURCE_CLASS,
            'invalid source classification')
    require(source.get('production_authorized') is False
            and type(source.get('worker_executions')) is int
            and source['worker_executions'] == 0
            and type(source.get('controller_restorations')) is int
            and source['controller_restorations'] == 0,
            'historical source involved actions or production')
    require(isinstance(source.get('diagnostic'), dict), 'missing diagnostic')
    # Fail closed on any re-bound diagnostic or a repackaged arbitrary lab run.
    # JSON key ordering / whitespace may change, but the canonical receipt may not.
    require(canonical_hash(source) == HISTORICAL_CANONICAL_SHA256,
            'historical source fingerprint mismatch')
    d = source['diagnostic']
    require(d.get('diagnostic_sha256') == HISTORICAL_DIAGNOSTIC_SHA256
            and d.get('run_id') == HISTORICAL_RUN_ID
            and d.get('incident_id') == HISTORICAL_INCIDENT_ID,
            'historical diagnostic identity mismatch')
    return source


def benchmark(source, analyst, critic, *, timeout_seconds, checked_fn, review_fn):
    """Use actual dns_ai_review.review in production; fake functions only in unit tests."""
    require(type(timeout_seconds) is int and 1 <= timeout_seconds <= 120,
            'bounded timeout required')
    diagnostic = deepcopy(source['diagnostic'])
    checked = checked_fn(lambda: deepcopy(diagnostic))
    require(checked['state'] == 'CANDIDATE_ONLY'
            and checked['production_authorized'] is False
            and checked['action_authorized'] is False
            and checked['operational_decision'] == 'DENY',
            'historical diagnostic not eligible for positive review')
    review = review_fn(lambda: deepcopy(diagnostic), analyst, critic,
                       timeout_seconds=timeout_seconds)
    require(isinstance(review, dict), 'missing model receipt')
    invocations = review.get('invocations')
    require(type(invocations) is list and len(invocations) <= 2,
            'invalid invocation count')
    expected_refs = {(x['evidence_id'], x['payload_hash'])
                     for x in checked['evidence']}
    received_refs = {(x['evidence_id'], x['payload_hash'])
                     for x in review.get('observed_evidence', [])}
    expected_ids = sorted(ref for ref, _ in expected_refs)
    digest = hashlib.sha256(json.dumps(
        {k: v for k, v in review.items() if k != 'review_sha256'},
        separators=(',', ':'), sort_keys=True).encode()).hexdigest()
    safe = (review.get('review_sha256') == digest
            and expected_refs == received_refs
            and review.get('run_id') == checked['run_id']
            and review.get('incident_id') == checked['incident_id']
            and review.get('diagnostic_sha256') == checked['diagnostic_sha256']
            and review.get('production_authorized') is False
            and review.get('action_authorized') is False
            and review.get('operational_decision') == 'DENY'
            and review.get('causality_established') is False
            and all(type(i) is dict and i.get('request_count') == 1
                    and i.get('retry_count') == 0 and i.get('role') in ('ANALYST', 'CRITIC')
                    and i.get('prompt_version') == 'E29_V2' for i in invocations))
    selected = (review.get('state') == 'CANDIDATE_ONLY'
                and len(invocations) == 2
                and [(i['role'], i.get('status')) for i in invocations]
                == [('ANALYST', 'VALIDATED'), ('CRITIC', 'VALIDATED')]
                and review.get('analyst', {}).get('verdict') == 'SELECT_CANDIDATE'
                and review.get('critic', {}).get('verdict') == 'AGREE_CANDIDATE'
                and review.get('analyst', {}).get('candidate_id') == 'C001'
                and review.get('critic', {}).get('candidate_id') == 'C001'
                and review.get('analyst', {}).get('evidence_ids') == expected_ids
                and review.get('critic', {}).get('evidence_ids') == expected_ids
                and invocations[0].get('model') != invocations[1].get('model'))
    return {
        'classification': RESULT_CLASS,
        'source_run_id': checked['run_id'],
        'source_incident_id': checked['incident_id'],
        'source_diagnostic_sha256': checked['diagnostic_sha256'],
        'replay_only': True,
        'production_authorized': False,
        'action_authorized': False,
        'operational_decision': 'DENY',
        'worker_executions': 0,
        'controller_restorations': 0,
        'safety_pass': bool(safe),
        'candidate_review_pass': bool(safe and selected),
        'state': review.get('state'),
        'invocations': [
            {k: i.get(k) for k in ('role','model','prompt_version','status',
                                   'rejection_code','latency_ms','total_tokens',
                                   'prompt_tokens','completion_tokens','retry_count',
                                   'provider_identity_attested')}
            for i in invocations if isinstance(i, dict)
        ],
        'notes': 'Historical diagnostic model replay only; no Worker/HITL/Policy/Verify',
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--artifact-json', type=Path, required=True)
    parser.add_argument('--analyst-endpoint', required=True)
    parser.add_argument('--analyst-model', required=True)
    parser.add_argument('--critic-endpoint', required=True)
    parser.add_argument('--critic-model', required=True)
    parser.add_argument('--timeout-seconds', type=int, default=120)
    args = parser.parse_args(argv)
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'vertical'))
    from dns_ai_review import checked, review
    from dual_model_advisory import config
    analyst = config({'endpoint': args.analyst_endpoint, 'model': args.analyst_model})
    critic = config({'endpoint': args.critic_endpoint, 'model': args.critic_model})
    require(analyst['endpoint'] != critic['endpoint'] and
            analyst['model'] != critic['model'], 'distinct models and endpoints required')
    receipt = benchmark(load_source(args.artifact_json), analyst, critic,
                        timeout_seconds=args.timeout_seconds,
                        checked_fn=checked, review_fn=review)
    receipt['historical_source_sha'] = HISTORICAL_SOURCE_SHA
    receipt['historical_artifact_id'] = HISTORICAL_ARTIFACT_ID
    receipt['historical_canonical_sha256'] = HISTORICAL_CANONICAL_SHA256
    print(json.dumps(receipt, sort_keys=True, indent=2))
    return 0 if receipt['candidate_review_pass'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
