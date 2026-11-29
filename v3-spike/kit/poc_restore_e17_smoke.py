"""Bind disposable rootless PostgreSQL restore to actual E17 LAB receipts."""
import hashlib
import json
import os
import re
import sys
import subprocess
from poc_restore_smoke import (CI_ROOT, Lifecycle, WRITERS, prove, require, snapshot,
                               verify_restore)

RUN = r'RUN-[A-F0-9]{16}'
HEX = r'[a-f0-9]{64}'
EVIDENCE = r'[A-Za-z0-9_.-]{1,128}'


def matches(pattern, value):
    return isinstance(value, str) and re.fullmatch(pattern, value) is not None


def binding(report, worker, gamma, boundary, *, expected_status='RECOVERED'):
    require(expected_status in ('RECOVERED', 'NOT_RECOVERED'), 'invalid Verify status')
    for receipt in (report, gamma, boundary):
        require(receipt['result'] == 'PASS' and receipt['production_authorized'] is False,
                'unqualified LAB receipt')
    require(report['classification'] == 'V3_TEMPORAL_E17_LAB_RUNTIME'
            and worker['classification'] == 'V3_E17_WORKER_RECEIPT_READBACK'
            and gamma['classification'] == 'V3_GAMMA_E17_REAL_READBACK'
            and boundary['classification'] == 'V3_TEMPORAL_BOUNDARY_RUNTIME',
            'wrong receipt classification')
    verify = report['verification']
    original, comparison, boundary_run = (report['workflow_id'], verify['comparison_run_id'],
                                           boundary['run_id'])
    runs = [original, comparison, boundary_run]
    require(all(matches(RUN, item) for item in runs) and len(set(runs)) == 3,
            'invalid distinct run identities')
    digest = report['action_receipt_sha256']
    actual = hashlib.sha256(json.dumps(report['action_receipt'], sort_keys=True,
                                      separators=(',', ':'), allow_nan=False).encode()).hexdigest()
    require(matches(HEX, digest) and digest == actual
            and worker['run_id'] == original and worker['action_receipt'] == report['action_receipt']
            and worker['production_authorized'] is False and worker['operational_decision'] == 'DENY'
            and worker['action_receipt_sha256'] == gamma['action_receipt_sha256'] == digest
            and gamma['original_run_id'] == verify['original_run_id'] == original
            and gamma['comparison_run_id'] == comparison
            and verify['action_receipt_sha256'] == digest
            and verify['production_authorized'] is False and verify['operational_decision'] == 'DENY'
            and verify['status'] == gamma['verification'] == expected_status
            and boundary['workflow_id'] == boundary_run and boundary['core_status'] == 'BLOCKED',
            'unbound E17 or boundary receipt')
    refs = {}
    for key in ('original_evidence', 'comparison_evidence'):
        group = verify[key]
        require(isinstance(group, list) and 1 <= len(group) <= 20, 'missing evidence')
        for item in group:
            eid, sha = item['evidence_id'], item['payload_hash']
            require(matches(EVIDENCE, eid) and matches(HEX, sha) and eid not in refs,
                    'invalid or duplicate evidence')
            refs[eid] = sha
    return {'runs': sorted(runs), 'boundary_run': boundary_run,
            'evidence': refs, 'action_receipt_sha256': digest}


def negative_binding(report, worker, gamma, boundary, positive):
    require(report.get('test_scenario') == 'POST_ACTION_INDEPENDENT_LAB_DELAY'
            and report.get('activity_executor') == 'DEDICATED_CI_SDK_WORKER'
            and report.get('post_action_disturbance') is True
            and report['verification']['measurements']['within_baseline_tolerance'] is False,
            'invalid negative episode')
    result = binding(report, worker, gamma, boundary, expected_status='NOT_RECOVERED')
    require(set(result['runs']) & set(positive['runs']) == {result['boundary_run']}
            and not set(result['evidence']) & set(positive['evidence'])
            and result['action_receipt_sha256'] != positive['action_receipt_sha256'],
            'negative episode reused positive identity')
    return result


def bound_snapshot(query, expected, *, project=snapshot):
    runs, refs, boundary = expected['runs'], expected['evidence'], expected['boundary_run']
    require(len(runs) == 3 and len(set(runs)) == 3 and all(matches(RUN, r) for r in runs)
            and boundary in runs and 2 <= len(refs) <= 40
            and all(matches(EVIDENCE, e) and matches(HEX, h) for e, h in refs.items()),
            'invalid SQL binding')

    def quoted(values):
        return ','.join("'" + value + "'" for value in sorted(values))

    actual_runs = json.loads(query(
        "SELECT coalesce(json_object_agg(run_id,mode),'{}')::text FROM aiops.runs WHERE run_id IN ("
        + quoted(runs) + ");"))
    require(actual_runs == {run: 'DEMO' for run in runs}, 'missing or non-DEMO run')
    actual_refs = json.loads(query(
        "SELECT coalesce(json_object_agg(evidence_id,payload_hash),'{}')::text FROM aiops.evidence "
        "WHERE evidence_id IN (" + quoted(refs) + ");"))
    require(actual_refs == refs, 'E17 evidence identity or digest mismatch')
    count = int(query("SELECT count(*) FROM aiops.execution_receipts WHERE run_id='"
                      + boundary + "' AND workflow_id='" + boundary + "';"))
    require(count == 1, 'missing exact Core execution receipt')
    return {**project(query), 'e17_binding': {'runs': runs, 'evidence_count': len(refs),
                                             'boundary_execution_receipt': True}}



# Only fixed, reviewed diagnostics may leave the disposable runner. Never print
# exception repr, subprocess arguments, SQL output, credentials or receipt data.
SAFE_REASONS = frozenset({
    'disposable rootless CI only', 'orchestration writer still running',
    'invalid receipt size', 'unqualified LAB receipt', 'wrong receipt classification',
    'invalid distinct run identities', 'unbound E17 or boundary receipt',
    'missing evidence', 'invalid or duplicate evidence', 'invalid SQL binding',
    'missing or non-DEMO run', 'E17 evidence identity or digest mismatch',
    'missing exact Core execution receipt', 'unexpected LAB application tables',
    'invalid LAB snapshot', 'invalid schema projection', 'invalid backup receipt',
    'invalid restore receipt', 'restore archive identity mismatch',
    'source changed during backup or restore', 'restored rows or schema differ',
    'source writer still running', 'default POC profile required',
    'invalid backup filename', 'expected SHA-256 required',
    'private canonical backup directory required', 'invalid private backup archive',
    'invalid custom archive', 'backup digest mismatch', 'ambiguous Docker identity',
    'missing source PostgreSQL', 'unverified source PostgreSQL',
    'restore destination exists', 'invalid volume creation receipt',
    'unverified restore volume', 'invalid restore container identity',
    'unverified restore container ownership', 'unsafe restore container',
    'restore database not ready', 'restore database not empty',
    'writer container identity missing', 'writer container changed on resume',
    'unexpected application physical ordinal difference',
})


def safe_reason(exc):
    if type(exc) is ValueError and len(exc.args) == 1 and isinstance(exc.args[0], str):
        if exc.args[0] in SAFE_REASONS:
            return exc.args[0]
    return type(exc).__name__


def announce(phase, status):
    print('post_e17_restore phase=' + phase + ' status=' + status, file=sys.stderr, flush=True)


class PostE17Lifecycle(Lifecycle):
    def start(self):
        # The source service graph has been extended by E17 CI overrides.
        # Do not recreate any existing writer with the default Compose graph.
        def identities():
            ids = {}
            for service in WRITERS:
                cid = self.compose(['ps', '--all', '-q', service],
                                   capture_output=True, text=True, timeout=20).stdout.strip()
                require(matches(r'[a-f0-9]{12,64}', cid), 'writer container identity missing')
                ids[service] = cid
            return ids
        announce('resume', 'START')
        before = identities()
        self.compose(['up', '-d', '--no-deps', '--no-recreate', '--no-build', '--pull', 'never',
                      '--wait', '--wait-timeout', '300', *WRITERS], timeout=360)
        require(identities() == before, 'writer container changed on resume')
        announce('resume', 'PASS')



# Metadata-only diagnostics. Compare fixed schema categories without exposing
# SQL definitions, row contents or credentials. Strict source equality remains;
# destination equality permits only the explicitly tested 008 attnum compaction.
SCHEMA_PARTS = {
    'columns': """SELECT coalesce(jsonb_agg(to_jsonb(c) ORDER BY table_name,ordinal_position),'[]')::text
 FROM (SELECT table_name,column_name,ordinal_position,data_type,udt_name,is_nullable,column_default
 FROM information_schema.columns WHERE table_schema='aiops') c;""",
    'constraints': """SELECT coalesce(jsonb_agg(to_jsonb(c) ORDER BY rel,name),'[]')::text
 FROM (SELECT conrelid::regclass::text rel,conname name,pg_get_constraintdef(oid) definition
 FROM pg_constraint WHERE connamespace='aiops'::regnamespace) c;""",
    'indexes': """SELECT coalesce(jsonb_agg(to_jsonb(i) ORDER BY tablename,indexname),'[]')::text
 FROM (SELECT tablename,indexname,indexdef FROM pg_indexes WHERE schemaname='aiops') i;""",
}


def read_schema_parts(query):
    metadata, parts = {}, {}
    for key, sql in SCHEMA_PARTS.items():
        raw = query(sql)
        require(isinstance(raw, bytes) and 0 < len(raw) <= 32*1024**2, 'invalid schema projection')
        metadata[key] = json.loads(raw)
        require(type(metadata[key]) is list, 'invalid schema projection')
        parts[key] = hashlib.sha256(raw).hexdigest()
    return metadata, parts


def schema_parts(query):
    return read_schema_parts(query)[1]


def verify_migrated_ordinals(source, destination):
    """Only permit compaction of the known 008 upgrade's single attnum gap.

    The CI upgrade drops the original 12th column, event_key, then appends
    the same column at attnum 13. pg_dump recreates it at visible position 12.
    No other table, field, logical order, index or constraint may differ.
    """
    from copy import deepcopy
    from e17_temporal_restore import canonical_schema
    canonical_schema(json.dumps(source))
    canonical_schema(json.dumps(destination))
    if source == destination:
        return False
    expected = deepcopy(source)
    events = [col for col in expected['columns'] if col['table_name'] == 'run_events']
    require(len(events) == 12
            and [col['ordinal_position'] for col in events] == list(range(1, 12)) + [13]
            and events[-1]['column_name'] == 'event_key',
            'unexpected application physical ordinal difference')
    events[-1]['ordinal_position'] = 12
    require(expected == destination, 'unexpected application physical ordinal difference')
    return True


def logical_projection(result, metadata):
    from e17_temporal_restore import canonical_schema
    logical = canonical_schema(json.dumps(metadata))
    return {**result, 'schema_sha256': logical['schema_sha256']}


def snapshot_difference(source, destination, source_parts, destination_parts):
    """Report only allowlisted table names, count deltas and equality booleans."""
    from e17_pg_restore import TABLES
    require(set(source['tables']) == set(destination['tables']) == TABLES,
            'unexpected LAB application tables')
    require(set(source_parts) == set(destination_parts) == set(SCHEMA_PARTS),
            'invalid schema projection')
    differing = {}
    for table in sorted(TABLES):
        left, right = source['tables'][table], destination['tables'][table]
        if left != right:
            require(type(left['rows']) is int and type(right['rows']) is int
                    and left['rows'] >= 0 and right['rows'] >= 0, 'invalid LAB snapshot')
            differing[table] = {'source_rows': left['rows'], 'destination_rows': right['rows'],
                                'digest_equal': left['sha256'] == right['sha256']}
    return {'schema_equal': source['schema_sha256'] == destination['schema_sha256'],
            'schema_parts_equal': {k: source_parts[k] == destination_parts[k] for k in SCHEMA_PARTS},
            'different_tables': differing,
            'binding_equal': source.get('e17_binding') == destination.get('e17_binding')}


def prove_with_diagnostics(ctl, expected):
    calls = 0
    projections = {}
    normalization = False

    def projected(query):
        nonlocal calls, normalization
        calls += 1
        phase = {1: 'source_before', 2: 'destination', 3: 'source_after'}.get(calls, 'unexpected_snapshot')
        announce(phase, 'START')
        result = bound_snapshot(query, expected)
        if 'negative_episode' in expected:
            negative = bound_snapshot(query, expected['negative_episode'], project=lambda _: {})
            result['e17_not_recovered_binding'] = {
                **negative['e17_binding'], 'verification': 'NOT_RECOVERED',
                'action_receipt_sha256': expected['negative_episode']['action_receipt_sha256']}
        if 'measured_receipt' in expected:
            from poc_restore_measured_observations import verify
            result['measured_observations'] = verify(query, expected['measured_receipt'])
            from poc_restore_measured_impact import verify as verify_impact
            result['measured_impact'] = verify_impact(query, expected['measured_receipt'],result['measured_observations'])
        if 'change_receipt' in expected:
            from poc_restore_verified_change import verify as verify_change
            result['verified_change'] = verify_change(query,expected['change_receipt'])
        metadata, parts = read_schema_parts(query)
        projections[phase] = (result, parts, metadata)
        if phase in ('destination', 'source_after'):
            source, source_parts, source_metadata = projections['source_before']
            delta = snapshot_difference(source, result, source_parts, parts)
            print('post_e17_restore_delta ' + phase + ' ' + json.dumps(delta, sort_keys=True),
                  file=sys.stderr, flush=True)
            if phase == 'source_after':
                require(source == result and source_parts == parts and source_metadata == metadata,
                        'source changed during backup or restore')
            else:
                normalization = verify_migrated_ordinals(source_metadata, metadata)
                require(normalization or source['schema_sha256'] == result['schema_sha256'],
                        'restored rows or schema differ')
        announce(phase, 'PASS')
        return logical_projection(result, metadata)

    def restore(*args):
        announce('archive_restore', 'START')
        result = verify_restore(*args)
        announce('archive_restore', 'PASS')
        return result

    announce('quiesced_restore', 'START')
    receipt = prove(ctl, project_snapshot=projected, restore=restore)
    require(calls == 3, 'invalid LAB snapshot')
    receipt['schema_comparison'] = {
        'logical_schema_equal': True,
        'physical_ordinal_compaction': normalization,
        'source_physical_schema_sha256': projections['source_before'][0]['schema_sha256'],
        'destination_physical_schema_sha256': projections['destination'][0]['schema_sha256'],
        'source_physical_unchanged': True,
        'allowed_difference': 'run_events.event_key:13->12' if normalization else 'NONE',
    }
    announce('quiesced_restore', 'PASS')
    return receipt


def main():
    try:
        require(os.environ.get('GITHUB_ACTIONS') == 'true'
                and os.environ.get('RUNNER_ENVIRONMENT') == 'github-hosted'
                and os.environ.get('V3_ROOT') == str(CI_ROOT)
                and os.getuid() != 0 and matches(r'[a-f0-9]{40}', os.environ.get('GITHUB_SHA')),
                'disposable rootless CI only')
        announce('preflight', 'START')
        ctl = PostE17Lifecycle(CI_ROOT)
        running = ctl.compose(['ps', '-q', '--status', 'running', 'worker'],
                              all_profiles=True, capture_output=True, text=True, timeout=20).stdout.strip()
        require(not running, 'orchestration writer still running')

        def read(name):
            raw = (CI_ROOT / name).read_bytes()
            require(0 < len(raw) <= 1024**2, 'invalid receipt size')
            return json.loads(raw)

        announce('receipt_binding', 'START')
        expected = binding(read('temporal-e17-product.json'),
                           read('temporal-e17-product-worker-replay.json'),
                           read('temporal-e17-product-gamma.json'),
                           read('temporal-boundary-replay.json'))
        expected['negative_episode'] = negative_binding(
            read('temporal-e17-not-recovered.json'),
            read('temporal-e17-not-recovered-worker-replay.json'),
            read('temporal-e17-not-recovered-gamma.json'),
            read('temporal-boundary-replay.json'), expected)
        expected['measured_receipt'] = read('multiasset-observed.json')
        expected['change_receipt'] = read('temporal-e17-core-change.json')
        announce('receipt_binding', 'PASS')
        receipt = prove_with_diagnostics(ctl, expected)
        receipt.update(classification='POC_ROOTLESS_POST_E17_PG_RESTORE_PROOF',
                       action_receipt_sha256=expected['action_receipt_sha256'],
                       core_business_stages_qualified=False, temporal_restore='NOT_RUN')
        print(json.dumps(receipt, sort_keys=True))
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        print('Post-E17 restore qualification failed: ' + safe_reason(exc), file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
