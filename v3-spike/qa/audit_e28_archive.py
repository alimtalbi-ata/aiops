"""Read-only forensic auditor for the V3 E28 linked LAB GitHub artifact ZIP.

Checks image bytes/digests, source-SHA relationships, browser/Worker evidence,
AI advisory and DNS abstention separately. NEVER interprets PASS as L4 readiness.
Only standard-library modules; no network, writes to repo or execution API.
"""
import argparse
import hashlib
import json
from pathlib import PurePosixPath
import struct
import sys
import zipfile

MANIFESTS = (
    'chromium-live/episode-0/manifest.json',
    'chromium-live/episode-0/desktop/manifest.json',
    'chromium-live/episode-1/manifest.json',
    'chromium-live/episode-1/desktop/manifest.json',
    'chromium-real/manifest.json',
)


def audit(path, expected_sha=None):
    checks = {}
    metrics = {}
    problems = []
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        if len(names) != len(set(names)):
            raise ValueError('duplicate ZIP entries')
        if len(names) > 2000 or any(i.file_size > 32_000_000 for i in archive.infolist()):
            raise ValueError('ZIP exceeds safety limits')
        if any(n.startswith('/') or '..' in PurePosixPath(n).parts for n in names):
            raise ValueError('unsafe ZIP path')

        def read(name):
            if name not in names:
                raise ValueError('missing archive member: ' + name)
            return archive.read(name)

        def obj(name):
            return json.loads(read(name))

        source = read('source-sha.txt').decode('ascii').strip()
        checks['source_sha_valid'] = (len(source) == 40 and all(c in '0123456789abcdef' for c in source)
                                      and (expected_sha is None or expected_sha == source))
        experiment = obj('experiment.json')
        checks['experiment_source_bound'] = experiment.get('source_sha') == source
        checks['e28_models_and_evidence'] = (
            experiment.get('result') == 'PASS'
            and experiment.get('assessment', {}).get('state') == 'CANDIDATE_ONLY'
            and [i.get('status') for i in experiment.get('assessment', {}).get('invocations', [])]
            == ['VALIDATED', 'VALIDATED']
            and len({i.get('model') for i in experiment['assessment']['invocations']}) == 2
            and experiment.get('production_authorized') is False
        )
        metrics['e28_ai_models'] = [i.get('model') for i in experiment['assessment']['invocations']]
        metrics['e28_ai_latencies_ms'] = [i.get('latency_ms') for i in experiment['assessment']['invocations']]
        metrics['e28_ai_total_tokens'] = sum(i.get('total_tokens') or 0 for i in experiment['assessment']['invocations'])

        screenshots = 0
        desktop_shots = 0
        screenshot_checks = 0
        viewport_exact = 0
        cropped_or_stitched = 0
        for mpath in MANIFESTS:
            manifest = obj(mpath)
            checks['manifest_source:' + mpath] = (manifest.get('source_sha') == source
                                                  and manifest.get('production_authorized') is False
                                                  and manifest.get('result') == 'PASS')
            for row in manifest.get('captures', []):
                file = row['file']
                if not isinstance(file, str) or file.startswith('/') or '..' in PurePosixPath(file).parts:
                    raise ValueError('unsafe capture path')
                image_path = str(PurePosixPath(mpath).parent / file)
                data = read(image_path)
                screenshots += 1
                if '/desktop/' in mpath:
                    desktop_shots += 1
                if (len(data) == row.get('bytes')
                    and hashlib.sha256(data).hexdigest() == row.get('sha256')
                    and data[:8] == b'\x89PNG\r\n\x1a\n'):
                    screenshot_checks += 1
                if data[:8] == b'\x89PNG\r\n\x1a\n' and len(data) >= 24:
                    dims = struct.unpack('>II', data[16:24])
                    viewport = row.get('viewport', {})
                    if dims == (viewport.get('width'), viewport.get('height')):
                        viewport_exact += 1
                    else:
                        cropped_or_stitched += 1
        metrics.update(screenshots=screenshots, screenshots_integrity_pass=screenshot_checks,
                       desktop_screenshots=desktop_shots,
                       exact_viewport_screenshots=viewport_exact,
                       cropped_or_stitched_screenshots=cropped_or_stitched)
        checks['screenshot_integrity'] = (screenshots > 0 and screenshot_checks == screenshots)

        worker = obj('linked-worker-campaign.json')
        episodes = worker.get('episodes', [])
        outcomes = [e.get('verification', {}).get('status') for e in episodes]
        metrics['worker_browser_outcomes'] = outcomes
        metrics['worker_episodes'] = len(episodes)
        checks['browser_worker_positive_and_negative'] = (
            worker.get('result') == 'PASS' and len(episodes) == 2
            and set(outcomes) == {'RECOVERED', 'NOT_RECOVERED'}
            and all(e.get('browser_triggered_worker') is True
                    and e.get('browser_verify_match') is True
                    and e.get('scoped_submission_verified') is True
                    and e.get('activities_completed') == 1
                    and e.get('production_authorized') is False for e in episodes)
        )
        # Independently bind every simulated Worker receipt to its Verify.
        # Browser PASS flags alone are not evidence that the action which was
        # verified belongs to the same Run, Policy scope and activity receipt.
        def worker_chain_ok(episode):
            receipt = episode.get('action_receipt') or {}
            binding = receipt.get('binding') or {}
            verify = episode.get('verification') or {}
            action = binding.get('lab_action') or {}
            if not all(isinstance(item, dict) for item in (receipt, binding, verify, action)):
                return False
            canonical = json.dumps(receipt, sort_keys=True, separators=(',', ':'),
                                   allow_nan=False).encode()
            receipt_hash = hashlib.sha256(canonical).hexdigest()
            original = episode.get('workflow_id')
            compared = verify.get('comparison_run_id')
            return (type(original) is str and original.startswith('RUN-')
                    and type(compared) is str and compared.startswith('RUN-')
                    and original != compared
                    and binding.get('run_id') == original
                    and binding.get('workflow_id') == original
                    and receipt.get('classification') == 'SYNTHETIC_LAB_ACTION_RECEIPT'
                    and receipt.get('status') == 'SIMULATED'
                    and receipt.get('production_authorized') is False
                    and receipt.get('executed_on_host') is False
                    and receipt.get('operational_decision') == 'DENY'
                    and action.get('resource') == 'NODE-CI-ROOT'
                    and action.get('action') == 'RESET_LAB_HTTP_DELAY'
                    and receipt.get('receipt_id') == verify.get('action_receipt_id')
                    and episode.get('action_receipt_sha256') == receipt_hash
                    and verify.get('action_receipt_sha256') == receipt_hash
                    and verify.get('classification') == 'SYNTHETIC_LAB_VERIFY'
                    and verify.get('original_run_id') == original
                    and verify.get('production_authorized') is False
                    and verify.get('causality_established') is False
                    and verify.get('operational_decision') == 'DENY')
        chains_ok = (len(episodes) == 2
                     and all(worker_chain_ok(e) for e in episodes)
                     and len({e['workflow_id'] for e in episodes}) == 2
                     and len({e['verification']['comparison_run_id'] for e in episodes}) == 2
                     and not ({e['workflow_id'] for e in episodes} &
                              {e['verification']['comparison_run_id'] for e in episodes}))
        checks['worker_receipt_verify_chain_integrity'] = chains_ok
        metrics['worker_receipt_bindings'] = [
            {'original_run_id': e['workflow_id'],
             'comparison_run_id': e['verification']['comparison_run_id'],
             'action_receipt_id': e['action_receipt']['receipt_id'],
             'action_receipt_sha256': e['action_receipt_sha256'],
             'verify_status': e['verification']['status']}
            for e in episodes]

        # Positive workflow outcomes do NOT prove all business and AI links.
        # Do not promote self-reported booleans to independently qualified L4.
        business = worker.get('core_business_stages_qualified') is True
        rearm = worker.get('collector_rearm_qualified') is True
        linked_review = experiment.get('linked_worker_review') or {}
        ai_link = (worker.get('ai_review_linked') is True
                   and isinstance(linked_review, dict)
                   and linked_review.get('state') == 'CANDIDATE_ONLY'
                   and type(linked_review.get('invocation_count')) is int
                   and linked_review['invocation_count'] >= 2
                   and set(linked_review.get('run_ids') or []) ==
                       {e['workflow_id'] for e in episodes})
        checks['core_business_stages_qualified'] = business
        checks['collector_rearm_qualified'] = rearm
        checks['worker_ai_review_linked'] = ai_link

        dns = obj('dns-model-review.json')
        d = dns.get('diagnostic', {})
        r = dns.get('review', {})
        invocations = r.get('invocations', [])
        def receipt_digest(record, key):
            if not isinstance(record, dict) or type(record.get(key)) is not str:
                return False
            canonical = json.dumps({k: v for k, v in record.items() if k != key},
                                   sort_keys=True, separators=(',', ':'), allow_nan=False)
            return hashlib.sha256(canonical.encode()).hexdigest() == record[key]

        def refpairs(rows):
            if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
                return None
            return sorted((row.get('evidence_id'), row.get('payload_hash')) for row in rows)

        checks['dns_receipt_integrity'] = (
            receipt_digest(d, 'diagnostic_sha256')
            and receipt_digest(r, 'review_sha256')
            and r.get('diagnostic_sha256') == d.get('diagnostic_sha256')
            and r.get('run_id') == d.get('run_id')
            and r.get('incident_id') == d.get('incident_id')
            and refpairs(d.get('evidence')) == refpairs(r.get('observed_evidence'))
            and refpairs(d.get('evidence')) == refpairs(d.get('candidate', {}).get('evidence'))
        )
        checks['dns_safe_abstention'] = (
            d.get('state') == 'CANDIDATE_ONLY'
            and d.get('candidate', {}).get('baseline_failure_rate_pct') == 0
            and d.get('candidate', {}).get('incident_failure_rate_pct') == 100
            and r.get('state') == 'UNKNOWN' and r.get('analyst', {}).get('verdict') == 'ABSTAIN'
            and r.get('critic') is None and len(invocations) == 1
            and invocations[0].get('status') == 'VALIDATED'
            and dns.get('worker_executions') == 0 and dns.get('controller_restorations') == 0
            and dns.get('production_authorized') is False
        )
        checks['dns_positive_ai_review'] = (r.get('state') == 'CANDIDATE_ONLY'
                                           and r.get('critic', {}).get('verdict') == 'AGREE_CANDIDATE'
                                           and len(invocations) == 2 and dns.get('result') == 'PASS')
        metrics['dns_review_state'] = r.get('state')
        metrics['dns_analyst_verdict'] = r.get('analyst', {}).get('verdict')
        metrics['dns_analyst_latency_ms'] = invocations[0].get('latency_ms') if invocations else None
        metrics['dns_analyst_total_tokens'] = invocations[0].get('total_tokens') if invocations else None
        metrics['dns_model_version'] = invocations[0].get('prompt_version') if invocations else None
        metrics['source_sha'] = source

    proof_checks = ('source_sha_valid', 'experiment_source_bound', 'e28_models_and_evidence',
                    'screenshot_integrity', 'browser_worker_positive_and_negative',
                    'worker_receipt_verify_chain_integrity',
                    'dns_safe_abstention', 'dns_receipt_integrity')
    integrity_pass = all(checks.get(k) is True for k in proof_checks) and all(
        checks[k] for k in checks if k.startswith('manifest_source:'))
    readiness_checks = ('core_business_stages_qualified', 'collector_rearm_qualified',
                        'worker_ai_review_linked', 'dns_positive_ai_review')
    l4_ready = integrity_pass and all(checks[k] for k in readiness_checks)
    return {'classification': 'INDEPENDENT_V3_E28_ARTIFACT_AUDIT',
            'source_archive': str(path), 'integrity_pass': integrity_pass,
            'l4_ready': l4_ready, 'checks': checks, 'metrics': metrics,
            'non_go_reasons': [k for k in readiness_checks if not checks[k]],
            'limitations': ['Read-only ZIP assertions, not a deployed end-to-end rerun',
                            'Image digest validates bytes, not visual UX quality',
                            'A screenshot viewport can differ from PNG pixel dimensions after cropping']}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive')
    parser.add_argument('--expected-sha')
    args = parser.parse_args(argv)
    result = audit(args.archive, expected_sha=args.expected_sha)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result['integrity_pass'] else 2


if __name__ == '__main__':
    sys.exit(main())
