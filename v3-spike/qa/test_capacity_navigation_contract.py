"""Regression controls for read-only multidomain navigation receipts."""
import copy
import unittest
from capacity_navigation_contract import FAMILIES, digest, navigation_plan, validate_navigation


def report_fixture():
    report = {'source_sha': 'a' * 40, 'cases': [], 'negative_cases': []}
    for i, kind in enumerate(FAMILIES):
        rid = f'RUN-{2*i+1:016X}'
        learned = {'case_id': f'LEARN-{i}', 'source_run_id': rid}
        report['cases'].append({'incident_type': kind, 'status': 'RECOVERED',
            'original_run_id': rid, 'learn': {'record': learned, 'case_sha256': digest(learned)}})
        report['negative_cases'].append({'incident_type': kind, 'status': 'ESCALATED',
            'original_run_id': f'RUN-{2*i+2:016X}'})
    return report


class NavigationContractTest(unittest.TestCase):
    def setUp(self):
        self.report = report_fixture()
        self.browser = {'source_sha': self.report['source_sha'], 'inference_performed': False,
            'production_authorized': False, 'navigation_views': navigation_plan(self.report)}

    def reject(self, mutation):
        browser = copy.deepcopy(self.browser)
        mutation(browser)
        with self.assertRaises(ValueError):
            validate_navigation(self.report, browser, strict=True)

    def test_exact_route(self):
        rows = self.browser['navigation_views']
        self.assertEqual([r['learned_reference_present'] for r in rows],
                         [True, False, True, False, True, False, True])
        self.assertEqual(rows[0], rows[-1])
        self.assertEqual(len({r['run_id'] for r in rows}), 6)
        self.assertEqual(validate_navigation(self.report, self.browser, strict=True),
                         {'strict_pass': True, 'transitions': 7})

    def test_legacy_is_not_strict(self):
        browser = {k: v for k, v in self.browser.items() if k != 'navigation_views'}
        self.assertEqual(validate_navigation(self.report, browser),
                         {'strict_pass': False, 'transitions': 0})
        with self.assertRaises(ValueError):
            validate_navigation(self.report, browser, strict=True)

    def test_type_confusion_not_a_boolean(self):
        for index, value in ((0, 1), (1, 0), (0, 1.0), (1, 0.0)):
            with self.subTest(index=index, value=value):
                self.reject(lambda b: b['navigation_views'][index].update(learned_reference_present=value))

    def test_swapped_runs(self):
        self.reject(lambda b: b['navigation_views'].__setitem__(slice(0, 2),
                    list(reversed(b['navigation_views'][:2]))))

    def test_stale_reference_on_refused_run(self):
        self.reject(lambda b: b['navigation_views'][1].update(case_id=b['navigation_views'][0]['case_id']))

    def test_wrong_catalog(self):
        self.reject(lambda b: b['navigation_views'][3].update(catalog_sha256='0'*64))

    def test_no_return(self):
        self.reject(lambda b: b['navigation_views'].pop())

    def test_inference_or_authority(self):
        for field in ('inference_performed', 'production_authorized'):
            with self.subTest(field=field):
                self.reject(lambda b: b.update({field: True}))

    def test_wrong_source(self):
        self.reject(lambda b: b.update(source_sha='0'*40))

    def test_duplicate_run(self):
        self.report['negative_cases'][0]['original_run_id'] = self.report['cases'][0]['original_run_id']
        with self.assertRaises(ValueError):
            navigation_plan(self.report)

    def test_forged_learn_binding(self):
        self.report['cases'][0]['learn']['record']['source_run_id'] = 'RUN-0000000000000000'
        self.report['cases'][0]['learn']['case_sha256'] = digest(self.report['cases'][0]['learn']['record'])
        with self.assertRaises(ValueError):
            navigation_plan(self.report)

if __name__ == '__main__':
    unittest.main()
