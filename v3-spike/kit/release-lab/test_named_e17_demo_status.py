import copy
import unittest
import named_e17_demo_status as demo

SHA = 'a' * 40

def receipts():
    cold = dict(classification='V3_FULL_ENTERPRISE_COLD_OCI_READBACK_ONLY',
                result='PASS', source_sha=demo.SOURCE, producer_run=demo.PRODUCER,
                bom_sha256=demo.BOM, producer_daemon=demo.PRODUCER_DAEMON,
                receiver_daemon='receiver', images=24, restored_manifests=24,
                application_containers_started=0, signature_verified=True,
                support_verified=True, sbom_verified=True, runtime_qualified=False,
                cold_install_qualified=False, product_build=False, production_authorized=False)
    sealed = dict(classification='V3_E17_SIGNED_NAMED_RENDER_ONLY',
                  result='PASS', source_sha=demo.SOURCE, bom_sha256=demo.BOM,
                  profile_sha256=demo.PROFILE, runtime_qualified=False,
                  cold_install_qualified=False, production_authorized=False)
    installed = dict(classification='V3_E17_NAMED_INSTALLED_LAB', source_sha=demo.SOURCE,
                     result='PASS', verification='RECOVERED', run_id='episode',
                     learn_qualified=False, browser_qualified=False, production_authorized=False)
    functional = dict(classification='V3_E17_SIGNED_COLD_FUNCTIONAL_LAB',
                      source_sha=demo.SOURCE, producer_run=demo.PRODUCER, receiver_sha=SHA,
                      receiver_daemon='receiver', bom_sha256=demo.BOM, profile_sha256=demo.PROFILE,
                      run_id='episode', result='PASS', verification='RECOVERED', product_build=False,
                      external_idp_in_signed_bom=False, companion_consoles_replayed=False,
                      production_authorized=False)
    return cold, sealed, installed, functional


class DemoStatusTests(unittest.TestCase):
    def check(self, rows):
        return demo.summarize(*rows, receiver_sha=SHA)

    def test_complete(self):
        report = self.check(receipts())
        self.assertEqual(report['functional_episode'], 'RECOVERED')
        self.assertEqual(report['l4'], 'HOLD')
        self.assertIs(report['production_authorized'], False)
        for key in ('browser', 'learn', 'companion_consoles'):
            self.assertEqual(report[key], 'NOT_PROVEN')

    def test_transport_only(self):
        self.assertEqual(self.check(receipts()[:2])['functional_episode'], 'NOT_PROVEN')

    def test_installed_only(self):
        self.assertEqual(self.check(receipts()[:3])['functional_episode'], 'NOT_PROVEN')

    def test_functional_without_installed(self):
        cold, sealed, _, functional = receipts()
        with self.assertRaises(ValueError):
            self.check((cold, sealed, None, functional))

    def test_mixed_or_promoted_receipts(self):
        for index, key, value in [
            (0, 'producer_run', 1), (0, 'images', 23), (0, 'receiver_daemon', demo.PRODUCER_DAEMON),
            (0, 'signature_verified', False), (0, 'application_containers_started', 1),
            (1, 'profile_sha256', 'foreign'), (1, 'runtime_qualified', True),
            (2, 'learn_qualified', True), (2, 'verification', 'FAILED'),
            (3, 'receiver_sha', 'b' * 40), (3, 'receiver_daemon', 'foreign'),
            (3, 'run_id', 'other'), (3, 'bom_sha256', 'foreign'),
            (3, 'production_authorized', True), (3, 'companion_consoles_replayed', True),
            (3, 'result', 'FAIL'),
        ]:
            with self.subTest(index=index, key=key):
                rows = copy.deepcopy(receipts())
                rows[index][key] = value
                with self.assertRaises(ValueError):
                    self.check(rows)


class DesktopStatusTests(unittest.TestCase):
    def desktop(self):
        return dict(classification='E17_CURRENT_SIGNED_DESKTOP_READ_ONLY_LAB', result='PASS',
                    source_sha=demo.SOURCE, producer_run=demo.PRODUCER, receiver_sha='b'*40,
                    bom_sha256=demo.BOM, profile_sha256=demo.PROFILE, receiver_daemon='desktop-daemon',
                    run_id='read-only-episode', http_sequence=[403,200,403], anonymous_http=401,
                    viewport=[1920,1080], command_attempts=0, capture_sha256='c'*64,
                    browser_image='127.0.0.1:15080/aiops-v3/enterprise-browser@sha256:'+'d'*64,
                    authenticated_human_approval=False, learn_qualified=False, production_authorized=False)

    def test_separate_desktop_evidence(self):
        original = demo.summarize(*receipts(), receiver_sha=SHA)
        result = demo.add_desktop(original, self.desktop(), receiver_sha='b'*40)
        self.assertEqual(result['browser'], 'READ_ONLY_HD_PASS')
        self.assertEqual(result['functional_episode'], 'RECOVERED')
        self.assertEqual(result['desktop_scope'], 'SEPARATE_READ_ONLY_LAB_EPISODE')
        self.assertEqual(result['next_step'], 'QUALIFY_NATIVE_COMPANION_CONSOLES')
        self.assertEqual(original['browser'], 'NOT_PROVEN')
        self.assertEqual(result['l4'], 'HOLD')

    def test_desktop_not_functional(self):
        original = demo.summarize(*receipts()[:2], receiver_sha=SHA)
        result = demo.add_desktop(original, self.desktop(), receiver_sha='b'*40)
        self.assertEqual(result['functional_episode'], 'NOT_PROVEN')
        self.assertEqual(result['next_step'], 'OBTAIN_COMPLETE_FUNCTIONAL_RECEIPTS')

    def test_desktop_mismatch(self):
        for key, value in (('receiver_sha','a'*40), ('source_sha','foreign'),
                           ('http_sequence',[403,200,200]), ('viewport',[1440,900]),
                           ('command_attempts',1), ('production_authorized',True),
                           ('capture_sha256','bad'), ('browser_image','latest')):
            with self.subTest(key=key):
                row = self.desktop()
                row[key] = value
                with self.assertRaises(ValueError):
                    demo.add_desktop({}, row, receiver_sha='b'*40)


if __name__ == '__main__':
    unittest.main()
