"""Independent assertions against the actual E28 GitHub artifact plus negative controls."""
import os
from pathlib import Path
import tempfile
import unittest
import zipfile
from audit_e28_archive import audit

ARCHIVE = Path(os.environ.get('AIOPS_E28_ARTIFACT_ZIP', '/mnt/data/github-actions-artifact-15326293709.zip'))
SHA = 'c28d5ce6d909144a832e528bc4ada01e9ef44825'


class TestE28Archive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not ARCHIVE.exists():
            raise unittest.SkipTest('actual GitHub Actions artifact not mounted')

    def test_real_archive_integrity_pass_l4_holds(self):
        r = audit(ARCHIVE, expected_sha=SHA)
        self.assertTrue(r['integrity_pass'])
        self.assertFalse(r['l4_ready'])
        self.assertEqual(len(r['non_go_reasons']), 4)

    def test_all_61_images_and_32_desktop(self):
        m = audit(ARCHIVE, expected_sha=SHA)['metrics']
        self.assertEqual(m['screenshots'], 61)
        self.assertEqual(m['screenshots_integrity_pass'], 61)
        self.assertEqual(m['desktop_screenshots'], 32)
        self.assertEqual(m['cropped_or_stitched_screenshots'], 29)

    def test_real_worker_positive_negative_and_dns_abstain(self):
        r = audit(ARCHIVE, expected_sha=SHA)
        self.assertTrue(r['checks']['browser_worker_positive_and_negative'])
        self.assertEqual(r['metrics']['worker_browser_outcomes'], ['RECOVERED', 'NOT_RECOVERED'])
        self.assertTrue(r['checks']['worker_receipt_verify_chain_integrity'])
        self.assertEqual(len(r['metrics']['worker_receipt_bindings']), 2)
        self.assertEqual([x['verify_status'] for x in r['metrics']['worker_receipt_bindings']],
                         ['RECOVERED', 'NOT_RECOVERED'])
        self.assertTrue(r['checks']['dns_safe_abstention'])
        self.assertFalse(r['checks']['dns_positive_ai_review'])

    def test_wrong_expected_source_sha_rejected(self):
        r = audit(ARCHIVE, expected_sha='a' * 40)
        self.assertFalse(r['integrity_pass'])
        self.assertFalse(r['checks']['source_sha_valid'])

    def test_tampered_capture_rejected(self):
        # Only the manifest-listed PNG bytes are modified; manifest SHA stays.
        with zipfile.ZipFile(ARCHIVE) as original:
            with tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / 'tampered.zip'
                image = 'chromium-live/episode-0/desktop/01-catalogue-1440x1000.png'
                with zipfile.ZipFile(path, 'w', compression=zipfile.ZIP_DEFLATED) as out:
                    for entry in original.infolist():
                        data = original.read(entry.filename)
                        if entry.filename == image:
                            data = data[:-1] + bytes([data[-1] ^ 1])
                        out.writestr(entry.filename, data)
                r = audit(path, expected_sha=SHA)
                self.assertFalse(r['integrity_pass'])
                self.assertEqual(r['metrics']['screenshots_integrity_pass'], 60)

    def test_tampered_dns_review_digest_rejected(self):
        # A forged review field with unchanged digest must fail integrity,
        # even when safe abstention and Worker=0 still look normal.
        import json
        with zipfile.ZipFile(ARCHIVE) as original:
            with tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / 'tampered-dns.zip'
                with zipfile.ZipFile(path, 'w', compression=zipfile.ZIP_DEFLATED) as out:
                    for entry in original.infolist():
                        data = original.read(entry.filename)
                        if entry.filename == 'dns-model-review.json':
                            receipt = json.loads(data)
                            receipt['review']['root_cause'] = 'FORGED_CAUSAL_CLAIM'
                            data = json.dumps(receipt).encode()
                        out.writestr(entry.filename, data)
                report = audit(path, expected_sha=SHA)
                self.assertFalse(report['integrity_pass'])
                self.assertFalse(report['checks']['dns_receipt_integrity'])
                self.assertTrue(report['checks']['dns_safe_abstention'])

    def _changed_campaign(self, change):
        import json
        with zipfile.ZipFile(ARCHIVE) as original:
            with tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / 'changed-campaign.zip'
                with zipfile.ZipFile(path, 'w', compression=zipfile.ZIP_DEFLATED) as out:
                    for entry in original.infolist():
                        data = original.read(entry.filename)
                        if entry.filename == 'linked-worker-campaign.json':
                            campaign = json.loads(data)
                            change(campaign)
                            data = json.dumps(campaign).encode()
                        out.writestr(entry.filename, data)
                return audit(path, expected_sha=SHA)

    def test_worker_binding_changed_run_is_rejected(self):
        def change(campaign):
            campaign['episodes'][0]['action_receipt']['binding']['run_id'] = 'RUN-FFFFFFFFFFFFFFFF'
        report = self._changed_campaign(change)
        self.assertFalse(report['checks']['worker_receipt_verify_chain_integrity'])
        self.assertFalse(report['integrity_pass'])
        self.assertFalse(report['l4_ready'])

    def test_worker_verify_receipt_hash_mismatch_is_rejected(self):
        def change(campaign):
            campaign['episodes'][1]['verification']['action_receipt_sha256'] = '0' * 64
        report = self._changed_campaign(change)
        self.assertFalse(report['checks']['worker_receipt_verify_chain_integrity'])
        self.assertFalse(report['integrity_pass'])

    def test_rebound_comparison_run_rejected(self):
        def change(campaign):
            campaign['episodes'][0]['verification']['comparison_run_id'] = campaign['episodes'][0]['workflow_id']
        report = self._changed_campaign(change)
        self.assertFalse(report['checks']['worker_receipt_verify_chain_integrity'])
        self.assertFalse(report['integrity_pass'])

    def test_boolean_ai_link_alone_is_not_positive_evidence(self):
        def change(campaign):
            campaign['ai_review_linked'] = True
            campaign['core_business_stages_qualified'] = True
            campaign['collector_rearm_qualified'] = True
        report = self._changed_campaign(change)
        self.assertFalse(report['checks']['worker_ai_review_linked'])
        self.assertFalse(report['l4_ready'])
        self.assertFalse(report['checks']['dns_positive_ai_review'])

    def test_duplicate_zip_name_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'duplicate.zip'
            with zipfile.ZipFile(path, 'w') as archive:
                archive.writestr('abc.json', '{}')
                import warnings
                with warnings.catch_warnings():
                    warnings.simplefilter('ignore', UserWarning)
                    archive.writestr('abc.json', '{}')
            with self.assertRaisesRegex(ValueError, 'duplicate ZIP'):
                audit(path)


if __name__ == '__main__':
    unittest.main()
