"""Fixture tests; actual SQL and restore execute in the rootless CI job."""
from copy import deepcopy
from contextlib import redirect_stderr
from types import SimpleNamespace
import io
import hashlib
import json
import unittest
from poc_restore_e17_smoke import binding, negative_binding, bound_snapshot, safe_reason, PostE17Lifecycle, snapshot_difference, schema_parts, verify_migrated_ordinals, logical_projection

R1, R2, R3 = ('RUN-000000000000000' + x for x in '123')
ACTION = {'classification': 'SYNTHETIC_LAB_ACTION_RECEIPT', 'status': 'SIMULATED'}
DIGEST = hashlib.sha256(json.dumps(ACTION, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
REFS = {'E1': 'b' * 64, 'E2': 'c' * 64}


class PostE17RestoreTests(unittest.TestCase):
    def setUp(self):
        self.report = {'classification': 'V3_TEMPORAL_E17_LAB_RUNTIME',
                       'result': 'PASS', 'production_authorized': False, 'workflow_id': R1,
                       'action_receipt': deepcopy(ACTION), 'action_receipt_sha256': DIGEST,
                       'verification': {
                           'original_run_id': R1, 'comparison_run_id': R2, 'status': 'RECOVERED',
                           'action_receipt_sha256': DIGEST, 'production_authorized': False,
                           'operational_decision': 'DENY',
                           'original_evidence': [{'evidence_id': 'E1', 'payload_hash': REFS['E1']}],
                           'comparison_evidence': [{'evidence_id': 'E2', 'payload_hash': REFS['E2']}]}}
        self.worker = {'classification': 'V3_E17_WORKER_RECEIPT_READBACK', 'run_id': R1,
                       'action_receipt': deepcopy(ACTION), 'action_receipt_sha256': DIGEST,
                       'production_authorized': False, 'operational_decision': 'DENY'}
        self.gamma = {'classification': 'V3_GAMMA_E17_REAL_READBACK', 'result': 'PASS',
                      'production_authorized': False, 'original_run_id': R1, 'comparison_run_id': R2,
                      'action_receipt_sha256': DIGEST, 'verification': 'RECOVERED'}
        self.boundary = {'classification': 'V3_TEMPORAL_BOUNDARY_RUNTIME', 'result': 'PASS',
                         'production_authorized': False, 'run_id': R3, 'workflow_id': R3,
                         'core_status': 'BLOCKED'}

    def expected(self):
        return binding(self.report, self.worker, self.gamma, self.boundary)

    def test_exact_receipts(self):
        self.assertEqual(self.expected()['runs'], [R1, R2, R3])
        self.assertEqual(self.expected()['evidence'], REFS)

    def test_negative_episode_is_independent_and_not_recovered(self):
        positive = self.expected()
        report, worker, gamma = map(deepcopy, (self.report, self.worker, self.gamma))
        r4, r5 = ('RUN-000000000000000' + x for x in '45')
        action = dict(ACTION, receipt_id='ACT-' + 'd'*32)
        digest = hashlib.sha256(json.dumps(action, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
        report.update(workflow_id=r4, action_receipt=action, action_receipt_sha256=digest,
                      test_scenario='POST_ACTION_INDEPENDENT_LAB_DELAY',
                      activity_executor='DEDICATED_CI_SDK_WORKER', post_action_disturbance=True)
        report['verification'].update(original_run_id=r4, comparison_run_id=r5,
            status='NOT_RECOVERED', action_receipt_sha256=digest,
            measurements={'within_baseline_tolerance': False},
            original_evidence=[{'evidence_id':'E3','payload_hash':'d'*64}],
            comparison_evidence=[{'evidence_id':'E4','payload_hash':'e'*64}])
        worker.update(run_id=r4, action_receipt=action, action_receipt_sha256=digest)
        gamma.update(original_run_id=r4, comparison_run_id=r5,
                     action_receipt_sha256=digest, verification='NOT_RECOVERED')
        result = negative_binding(report, worker, gamma, self.boundary, positive)
        self.assertEqual(result['runs'], sorted([R3,r4,r5]))
        self.assertEqual(result['evidence'], {'E3':'d'*64,'E4':'e'*64})
        for key,value in (('activity_executor','V3_PRODUCT_WORKER'),('post_action_disturbance',False)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                negative_binding(dict(report, **{key:value}),worker,gamma,self.boundary,positive)
        with self.assertRaises(ValueError):
            negative_binding(report,worker,dict(gamma,verification='RECOVERED'),self.boundary,positive)
        with self.assertRaises(ValueError):
            negative_binding(report,worker,gamma,self.boundary,dict(positive,runs=[R3,r4,R2]))
        with self.assertRaises(ValueError):
            negative_binding(report,worker,gamma,self.boundary,dict(positive,evidence={'E3':'d'*64}))
        with self.assertRaises(ValueError):
            negative_binding(report,worker,gamma,self.boundary,dict(positive,action_receipt_sha256=digest))

    def test_wrong_receipt_and_live_rejected(self):
        self.worker['action_receipt_sha256'] = '0' * 64
        with self.assertRaises(ValueError):
            self.expected()
        self.worker['action_receipt_sha256'] = DIGEST
        self.gamma['production_authorized'] = True
        with self.assertRaises(ValueError):
            self.expected()

    def test_changed_action_receipt_rejected(self):
        self.report['action_receipt']['status'] = 'CHANGED'
        self.worker['action_receipt']['status'] = 'CHANGED'
        with self.assertRaises(ValueError):
            self.expected()

    def test_duplicate_evidence_rejected(self):
        self.report['verification']['comparison_evidence'] = deepcopy(
            self.report['verification']['original_evidence'])
        with self.assertRaises(ValueError):
            self.expected()

    def check_projection(self, replies):
        seq = iter(replies)
        return bound_snapshot(lambda q: next(seq), self.expected(),
                              project=lambda q: {'tables': {}, 'schema_sha256': 'fixture'})

    def test_exact_projection(self):
        receipt = self.check_projection([json.dumps({r: 'DEMO' for r in (R1, R2, R3)}),
                                         json.dumps(REFS), b'1'])
        self.assertEqual(receipt['e17_binding']['evidence_count'], 2)

    def test_missing_evidence_live_and_execution_receipt_rejected(self):
        runs = {r: 'DEMO' for r in (R1, R2, R3)}
        for replies in ([json.dumps({**runs, R2: 'LIVE'}), json.dumps(REFS), b'1'],
                        [json.dumps(runs), json.dumps({'E1': REFS['E1']}), b'1'],
                        [json.dumps(runs), json.dumps(REFS), b'0']):
            with self.subTest(replies=replies), self.assertRaises(ValueError):
                self.check_projection(replies)

    def test_sql_injection_rejected_before_query(self):
        expected = self.expected()
        expected['evidence']["bad'"] = DIGEST
        with self.assertRaises(ValueError):
            bound_snapshot(lambda q: self.fail('unexpected SQL'), expected)


    def test_diagnostics_allowlist_never_emits_arbitrary_error_text(self):
        self.assertEqual(safe_reason(ValueError('source changed during backup or restore')),
                         'source changed during backup or restore')
        self.assertEqual(safe_reason(ValueError('secret token or SQL data')), 'ValueError')
        self.assertEqual(safe_reason(KeyError('secret')), 'KeyError')

    def test_resume_never_recreates_writers(self):
        ctl = object.__new__(PostE17Lifecycle)
        calls = []
        def compose(args, **kwargs):
            calls.append(args)
            return SimpleNamespace(stdout='a'*64 if args[0] == 'ps' else '')
        ctl.compose = compose
        with redirect_stderr(io.StringIO()):
            ctl.start()
        start = next(args for args in calls if args[0] == 'up')
        self.assertIn('--no-recreate', start)
        self.assertIn('--no-deps', start)
        self.assertIn('--no-build', start)
        self.assertEqual(start[-4:], ['core', 'twin', 'evidence', 'policy'])

    def test_resume_rejects_replaced_writer(self):
        ctl = object.__new__(PostE17Lifecycle)
        started = False
        def compose(args, **kwargs):
            nonlocal started
            if args[0] == 'up':
                started = True
            return SimpleNamespace(stdout=('b' if started else 'a')*64)
        ctl.compose = compose
        with redirect_stderr(io.StringIO()), self.assertRaisesRegex(ValueError, 'writer container changed'):
            ctl.start()


    def test_difference_reports_only_allowlisted_metadata(self):
        from e17_pg_restore import TABLES
        source = {'tables': {name: {'rows': 1, 'sha256': 'source'} for name in TABLES},
                  'schema_sha256': 'source_schema', 'e17_binding': {'private': 'source_secret'}}
        dest = deepcopy(source)
        dest['tables']['evidence']['sha256'] = 'destination'
        dest['tables']['runs']['rows'] = 2
        dest['schema_sha256'] = 'dest_schema'
        dest['e17_binding'] = {'private': 'destination_secret'}
        parts = dict.fromkeys(('columns', 'constraints', 'indexes'), 'source')
        after = dict(parts, indexes='destination')
        delta = snapshot_difference(source, dest, parts, after)
        self.assertEqual(set(delta['different_tables']), {'evidence', 'runs'})
        self.assertEqual(delta['different_tables']['evidence'],
                         {'source_rows': 1, 'destination_rows': 1, 'digest_equal': False})
        self.assertFalse(delta['schema_equal'])
        self.assertEqual(delta['schema_parts_equal'],
                         {'columns': True, 'constraints': True, 'indexes': False})
        self.assertFalse(delta['binding_equal'])
        self.assertNotIn('secret', json.dumps(delta))
        self.assertNotIn('source_schema', json.dumps(delta))
        dest['tables']['secret_table'] = {'rows': 1, 'sha256': 'secret'}
        with self.assertRaises(ValueError):
            snapshot_difference(source, dest, parts, after)

    def test_schema_parts_hash_fixed_bounded_queries(self):
        calls = []
        def query(sql):
            calls.append(sql)
            return b'[]'
        parts = schema_parts(query)
        self.assertEqual(set(parts), {'columns', 'constraints', 'indexes'})
        self.assertEqual(len(calls), 3)
        self.assertEqual(len(set(parts.values())), 1)
        with self.assertRaises(ValueError):
            schema_parts(lambda sql: b'')


    def ordinal_fixture(self):
        names = ('event_id', 'run_id', 'sequence', 'stage', 'event_type', 'status',
                 'occurred_at', 'evidence_ids', 'decision', 'confidence', 'payload', 'event_key')
        columns = [dict(table_name='run_events', column_name=name,
                        ordinal_position=i+1 if i < 11 else 13,
                        data_type='text', udt_name='text', is_nullable='YES', column_default=None)
                   for i, name in enumerate(names)]
        columns.append(dict(columns[0], table_name='runs', column_name='run_id', ordinal_position=1))
        source = {'columns':columns, 'constraints':[{'name':'fixture'}], 'indexes':[{'name':'fixture'}]}
        destination = deepcopy(source)
        destination['columns'][11]['ordinal_position'] = 12
        return source, destination

    def test_only_known_migration_compaction_accepted(self):
        source, destination = self.ordinal_fixture()
        self.assertTrue(verify_migrated_ordinals(source, destination))
        self.assertFalse(verify_migrated_ordinals(source, deepcopy(source)))
        left = logical_projection({'tables':{'fixture':{'rows':1}},'schema_sha256':'physical1'},source)
        right = logical_projection({'tables':{'fixture':{'rows':1}},'schema_sha256':'physical2'},destination)
        self.assertEqual(left,right)

    def test_other_metadata_or_order_changes_rejected(self):
        source, destination = self.ordinal_fixture()
        for field, value in (('data_type','integer'), ('udt_name','int4'),
                             ('is_nullable','NO'), ('column_default','42'),
                             ('column_name','renamed'), ('ordinal_position',14)):
            changed = deepcopy(destination)
            changed['columns'][11][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                verify_migrated_ordinals(source, changed)
        for part in ('constraints','indexes'):
            changed = deepcopy(destination)
            changed[part][0]['name']='changed'
            with self.subTest(part=part), self.assertRaises(ValueError):
                verify_migrated_ordinals(source, changed)
        changed = deepcopy(destination)
        changed['columns'][-1]['ordinal_position'] = 2
        with self.assertRaises(ValueError):
            verify_migrated_ordinals(source, changed)
        changed = deepcopy(destination)
        changed['columns'][0]['column_name'],changed['columns'][1]['column_name'] = (
            changed['columns'][1]['column_name'],changed['columns'][0]['column_name'])
        with self.assertRaises(ValueError):
            verify_migrated_ordinals(source, changed)


if __name__ == '__main__':
    unittest.main()
