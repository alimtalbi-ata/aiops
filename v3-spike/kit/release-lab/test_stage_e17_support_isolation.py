import contextlib
import importlib.util
import io
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

spec = importlib.util.spec_from_file_location('stage', Path(__file__).with_name('stage-e17-target.py'))
stage = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stage)

# Synthetic digest, only to exercise stage's format check.
REF = '127.0.0.1:15080/aiops-v3/worker@sha256:' + 'a' * 64
PROBE = """
import importlib
from pathlib import Path
import sys
root = Path(sys.argv[1]).resolve(strict=True)
sys.path.insert(0, str(root))
for name in sys.argv[2:]:
    module = importlib.import_module(name)
    if Path(module.__file__).resolve(strict=True) != root / (name.replace('.', '/') + '.py'):
        raise SystemExit('unexpected module origin: ' + name)
"""

class SupportIsolation(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.src, self.out = self.root / 'src', self.root / 'out'
        for path in (self.src / 'kit', self.src / 'vertical'):
            path.mkdir(parents=True)
        for name in stage.KIT:
            (self.src / 'kit' / name).write_text('# fixture\n')
        for name in stage.VERTICAL:
            (self.src / 'vertical' / (name + '.py')).write_text('# fixture\n')
        policy = self.src.parent / 'app' / 'policy'
        policy.mkdir(parents=True)
        for name in stage.POLICY:
            (policy / (name + '.py')).write_text('# fixture\n')
        self.entry = self.src / 'vertical' / 'collector_archived_rearm.py'
        self.entry.write_text('from e17_readback import marker\n')
        (self.src / 'vertical' / 'e17_readback.py').write_text('marker = 1\n')

    def build(self):
        with contextlib.redirect_stdout(io.StringIO()):
            stage.stage(self.src, self.out, REF)

    def probe(self, *names):
        return subprocess.run([sys.executable, '-I', '-S', '-B', '-c', PROBE,
                               str(self.out / 'vertical'), *names],
                              cwd=self.root, capture_output=True, text=True, timeout=10)

    def test_report_is_bound_to_allowlist_not_count(self):
        import copy
        with contextlib.redirect_stdout(io.StringIO()):
            report = stage.stage(self.src, self.out, REF)
        self.assertEqual(stage.validate_report(report), report)
        path = 'vertical/learned_decision_projection.py'
        for mutate in (
            lambda f: f.pop(path),
            lambda f: f.update({'vertical/foreign.py': '0' * 64}),
            lambda f: f.update({path: 'invalid'}),
            lambda f: f.update({'vertical/foreign.py': f.pop(path)}),
        ):
            changed = copy.deepcopy(report)
            mutate(changed['files'])
            with self.assertRaises(ValueError):
                stage.validate_report(changed)

    def test_standard_campaign_probe_in_signed_target(self):
        path = self.src / 'kit' / 'e17_application_probe.py'
        path.write_text('MARKER = "signed target fixture"\n')
        self.build()
        result = subprocess.run([sys.executable, '-I', '-S', '-B', '-c', PROBE,
                                 str(self.out / 'kit'), 'e17_application_probe'],
                                cwd=self.root, capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.out / 'kit' / path.name).read_bytes(), path.read_bytes())

    def test_import_only_staged_modules(self):
        self.build()
        result = self.probe('collector_archived_rearm', 'e17_readback')
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_learn_projection_is_staged_with_ledger_and_telemetry(self):
        module = self.src / 'vertical' / 'learned_decision_projection.py'
        self.assertIn('learned_decision_projection', stage.VERTICAL)
        module.write_text('marker = 1\n')
        for name in ('ai_invocation_ledger', 'gamma_ai_telemetry'):
            (self.src / 'vertical' / (name + '.py')).write_text(
                'from learned_decision_projection import marker\n')
        self.build()
        self.assertTrue((self.out / 'vertical' / module.name).is_file())
        result = self.probe('ai_invocation_ledger', 'gamma_ai_telemetry')
        self.assertEqual(result.returncode, 0, result.stderr)
        (self.out / 'vertical' / module.name).unlink()
        result = self.probe('ai_invocation_ledger', 'gamma_ai_telemetry')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('learned_decision_projection', result.stderr)

    def test_legacy_observation_review_is_staged_with_clock(self):
        module = self.src / 'vertical' / 'enterprise_legacy_observation_review.py'
        self.assertIn('enterprise_legacy_observation_review', stage.VERTICAL)
        module.write_text('marker = 1\n')
        (self.src / 'vertical' / 'enterprise_clock.py').write_text(
            'from enterprise_legacy_observation_review import marker\n')
        self.build()
        result = self.probe('enterprise_clock')
        self.assertEqual(result.returncode, 0, result.stderr)
        (self.out / 'vertical' / module.name).unlink()
        result = self.probe('enterprise_clock')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('enterprise_legacy_observation_review', result.stderr)

    def test_dependency_archive_transitive_imports_are_staged(self):
        for name in ('dependency_component_archive', 'lab_service_dependency_fixtures'):
            self.assertIn(name, stage.VERTICAL)
        (self.src / 'vertical' / 'recovery_verify.py').write_text(
            'from dependency_component_archive import marker\n')
        (self.src / 'vertical' / 'dependency_component_archive.py').write_text(
            'from lab_service_dependency_fixtures import marker\n')
        (self.src / 'vertical' / 'lab_service_dependency_fixtures.py').write_text('marker = 1\n')
        self.build()
        result = self.probe('recovery_verify')
        self.assertEqual(result.returncode, 0, result.stderr)
        (self.out / 'vertical' / 'lab_service_dependency_fixtures.py').unlink()
        result = self.probe('recovery_verify')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('lab_service_dependency_fixtures', result.stderr)

    def test_e32_ledger_transitive_imports_are_staged(self):
        names = ('dependency_preaction', 'dependency_preaction_review',
                 'dependency_preaction_review_binding', 'dependency_preaction_evidence')
        for name in names:
            self.assertIn(name, stage.VERTICAL)
        vertical = self.src / 'vertical'
        (vertical / 'ai_invocation_ledger.py').write_text(
            'from dependency_preaction_review_binding import marker\n')
        (vertical / 'dependency_preaction_review_binding.py').write_text(
            'from dependency_preaction_evidence import marker\n')
        (vertical / 'dependency_preaction_evidence.py').write_text('marker = 1\n')
        self.build()
        result = self.probe('ai_invocation_ledger')
        self.assertEqual(result.returncode, 0, result.stderr)
        (self.out / 'vertical' / 'dependency_preaction_evidence.py').unlink()
        result = self.probe('ai_invocation_ledger')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('dependency_preaction_evidence', result.stderr)

    def test_e32_guarded_publication_is_staged_with_ledger(self):
        for name in ('dependency_guarded_publication', 'authority_guard_operations_candidate',
                     'enterprise_historical_correlation'):
            self.assertIn(name, stage.VERTICAL)
        vertical = self.src / 'vertical'
        (vertical / 'ai_invocation_ledger.py').write_text(
            'from dependency_guarded_publication import marker\n')
        (vertical / 'dependency_guarded_publication.py').write_text(
            'from authority_guard_operations_candidate import marker\n')
        (vertical / 'authority_guard_operations_candidate.py').write_text('marker = 1\n')
        self.build()
        result = self.probe('ai_invocation_ledger')
        self.assertEqual(result.returncode, 0, result.stderr)
        (self.out / 'vertical' / 'dependency_guarded_publication.py').unlink()
        result = self.probe('ai_invocation_ledger')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('dependency_guarded_publication', result.stderr)

    def test_e32_verify_admission_policy_import_closure(self):
        vertical = self.src / 'vertical'
        policy = self.src.parent / 'app' / 'policy'
        (vertical / 'recovery_verify.py').write_text('from dependency_admission_journal import marker\n')
        (vertical / 'dependency_admission_journal.py').write_text(
            'from dependency_policy_preflight import marker\nfrom policy.lab_admission_journal import marker\n')
        (vertical / 'dependency_policy_preflight.py').write_text('from policy.lab_autonomy import marker\n')
        (policy / 'lab_admission_journal.py').write_text('from .lab_autonomy import marker\n')
        (policy / 'lab_autonomy.py').write_text('marker = 1\n')
        self.build()
        result = self.probe('recovery_verify', 'dependency_admission_journal', 'policy.lab_admission_journal', 'policy.lab_autonomy')
        self.assertEqual(result.returncode, 0, result.stderr)
        (self.out / 'vertical' / 'policy' / 'lab_autonomy.py').unlink()
        result = self.probe('recovery_verify')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('policy.lab_autonomy', result.stderr)

    def test_enterprise_proxy_history_closure_and_no_owner_endpoint(self):
        names = ('lab_enterprise_component_proxies', 'enterprise_proxy_archive',
                 'enterprise_proxy_ai_review', 'enterprise_proxy_preaction',
                 'enterprise_proxy_preaction_review', 'enterprise_proxy_preaction_binding',
                 'enterprise_proxy_guarded_publication', 'enterprise_proxy_policy_preflight',
                 'enterprise_proxy_admission_journal', 'enterprise_proxy_verify_evidence',
                 'enterprise_proxy_gamma_history', 'enterprise_proxy_resolution_memory')
        for name in names:
            self.assertIn(name, stage.VERTICAL)
        self.assertNotIn('enterprise_proxy_owner_http', stage.VERTICAL)
        vertical = self.src / 'vertical'
        # Simulate the reviewed import closure in a checkout-independent probe.
        for i, name in enumerate(names):
            (vertical / (name + '.py')).write_text(
                ('marker = 1\n' if i == 0 else
                 'from ' + names[i-1] + ' import marker\n'))
        (vertical / 'http_demo.py').write_text('from enterprise_proxy_gamma_history import marker\n')
        (vertical / 'enterprise_proxy_owner_http.py').write_text('raise RuntimeError("owner must not be staged")\n')
        self.build()
        self.assertFalse((self.out / 'vertical' / 'enterprise_proxy_owner_http.py').exists())
        result = self.probe('http_demo', 'enterprise_proxy_resolution_memory')
        self.assertEqual(result.returncode, 0, result.stderr)
        (self.out / 'vertical' / 'enterprise_proxy_archive.py').unlink()
        result = self.probe('http_demo')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('enterprise_proxy_archive', result.stderr)

    def test_unreviewed_policy_module_refused(self):
        self.entry.write_text('from policy.unreviewed import marker\n')
        with self.assertRaisesRegex(ValueError, 'unreviewed local dependencies'):
            self.build()
        self.assertFalse(self.out.exists())

    def test_unreviewed_relative_policy_module_refused(self):
        (self.src.parent / 'app' / 'policy' / 'lab_admission_journal.py').write_text(
            'from .unreviewed import marker\n')
        with self.assertRaisesRegex(ValueError, 'unreviewed local dependencies'):
            self.build()
        self.assertFalse(self.out.exists())

    def test_missing_staged_dependency_cannot_use_source_checkout(self):
        self.build()
        (self.out / 'vertical' / 'e17_readback.py').unlink()
        result = self.probe('collector_archived_rearm')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('ModuleNotFoundError', result.stderr)

    def test_dynamic_import_requires_runtime_gate(self):
        self.entry.write_text("import importlib\nimportlib.import_module('missing_dynamic_dependency')\n")
        self.build()  # static AST gate does not resolve dynamic module names
        result = self.probe('collector_archived_rearm')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('missing_dynamic_dependency', result.stderr)

class RealSupportIsolation(unittest.TestCase):
    def test_real_staged_support_imports_without_checkout(self):
        source = Path(__file__).resolve().parents[2]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            out = root / 'support'
            with contextlib.redirect_stdout(io.StringIO()):
                report = stage.stage(source, out, REF)
            self.assertEqual(len(report['files']), len(stage.KIT) + len(stage.VERTICAL) + len(stage.POLICY) + 1)
            self.assertEqual(set(p.stem for p in (out / 'vertical').glob('*.py')),
                             set(stage.VERTICAL))
            result = subprocess.run(
                [sys.executable, '-I', '-S', '-B', '-c', PROBE,
                 str(out / 'vertical'), *stage.VERTICAL,
                 *('policy.' + name for name in stage.POLICY)],
                cwd=root, capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == '__main__':
    unittest.main()
