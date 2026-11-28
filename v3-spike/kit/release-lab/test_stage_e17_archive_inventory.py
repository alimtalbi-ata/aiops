import contextlib
import hashlib
import importlib.util
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('stage', Path(__file__).with_name('stage-e17-target.py'))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
# A synthetic digest is used only for testing string validation; no image pulled.
REF = '127.0.0.1:15080/aiops-v3/worker@sha256:' + 'a' * 64

class StageTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.src = self.root / 'src'
        self.out = self.root / 'out'
        for folder in ('kit', 'vertical'):
            (self.src / folder).mkdir(parents=True, exist_ok=True)
        for name in m.KIT:
            (self.src / 'kit' / name).write_text('# synthetic fixture\n')
        for name in m.VERTICAL:
            (self.src / 'vertical' / (name + '.py')).write_text('# synthetic fixture\n')
        (self.src / 'vertical' / 'collector_archived_rearm.py').write_text('from e17_readback import read_worker_receipt\n')

    def run_stage(self, ref=REF):
        with contextlib.redirect_stdout(io.StringIO()):
            return m.stage(self.src, self.out, ref)

    def test_inventory_and_hashes(self):
        r = self.run_stage()
        self.assertEqual(len(m.VERTICAL), 40)
        self.assertEqual(len(set(m.VERTICAL)), 40)
        self.assertEqual(len(r['files']), 45)
        self.assertFalse(r['production_authorized'])
        self.assertEqual(r['runtime'], 'NOT_RUN')
        self.assertEqual({p.relative_to(self.out).as_posix() for p in self.out.rglob('*') if p.is_file()}, set(r['files']))
        for name, digest in r['files'].items():
            self.assertEqual(hashlib.sha256((self.out / name).read_bytes()).hexdigest(), digest)
        self.assertIn('FROM ' + REF, (self.out / 'Dockerfile').read_text())

    def test_omitted_dependency(self):
        with patch.object(m, 'VERTICAL', tuple(n for n in m.VERTICAL if n != 'e17_readback')):
            with self.assertRaisesRegex(ValueError, 'unreviewed local dependency: e17_readback'):
                self.run_stage()
        self.assertFalse(self.out.exists())

    def test_missing_source(self):
        (self.src / 'vertical' / 'e17_readback.py').unlink()
        with self.assertRaisesRegex(ValueError, 'missing or linked source'):
            self.run_stage()
        self.assertFalse(self.out.exists())

    def test_symlink(self):
        p = self.src / 'vertical' / 'e17_readback.py'
        p.unlink()
        p.symlink_to(self.src / 'vertical' / 'core_read.py')
        with self.assertRaisesRegex(ValueError, 'missing or linked source'):
            self.run_stage()
        self.assertFalse(self.out.exists())

    def test_digest_refusal(self):
        with self.assertRaisesRegex(ValueError, 'verified disposable Worker digest'):
            self.run_stage('worker:latest')
        self.assertFalse(self.out.exists())

    def test_existing_destination(self):
        self.out.mkdir()
        p = self.out / 'sentinel'
        p.write_text('keep')
        with self.assertRaisesRegex(ValueError, 'fresh build context required'):
            self.run_stage()
        self.assertEqual(p.read_text(), 'keep')

    def test_unreviewed_module(self):
        (self.src / 'vertical' / 'outside.py').write_text('')
        (self.src / 'vertical' / 'collector_archived_rearm.py').write_text('import outside\n')
        with self.assertRaisesRegex(ValueError, 'unreviewed local dependency: outside'):
            self.run_stage()
        self.assertFalse(self.out.exists())

    def test_invalid_python(self):
        (self.src / 'vertical' / 'e17_readback.py').write_text('def broken(')
        with self.assertRaises(SyntaxError):
            self.run_stage()
        self.assertFalse(self.out.exists())

if __name__ == '__main__':
    unittest.main()
