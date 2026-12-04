import io
import json
from pathlib import Path
import tempfile
import unittest
import warnings
import zipfile
import build_client_kit as kit


class KitTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name).resolve()
        self.pins={}
        for name in ('a.py','b.py'):
            relative='fixture/'+name;p=self.root/kit.PREFIX/relative;p.parent.mkdir(parents=True,exist_ok=True)
            raw=('print('+repr(name)+')\n').encode();p.write_bytes(raw);self.pins[relative]=kit.blob(raw)
    def build(self):return kit.build(self.root,self.pins)
    def mutate(self,name,raw,extra=False):
        out=io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(self.build())) as z,zipfile.ZipFile(out,'w') as w:
            for i in z.infolist():w.writestr(i,raw if not extra and i.filename==name else z.read(i))
            if extra:
                with warnings.catch_warnings():warnings.simplefilter('ignore');w.writestr(name,raw)
        return out.getvalue()
    def test_exact_deterministic(self):
        a=self.build();self.assertEqual(a,self.build());r=kit.verify(a,self.pins);self.assertEqual(r['files'],3);self.assertFalse(r['runtime_qualified'])
    def test_changed_checkout(self):
        (self.root/kit.PREFIX/'fixture/a.py').write_text('changed')
        with self.assertRaisesRegex(ValueError,'source identity'):self.build()
    def test_symlink(self):
        p=self.root/kit.PREFIX/'fixture/a.py';p.unlink();p.symlink_to(p.parent/'b.py')
        with self.assertRaisesRegex(ValueError,'unsafe source'):self.build()
    def test_changed_package(self):
        with self.assertRaisesRegex(ValueError,'kit source'):kit.verify(self.mutate('a.py',b'changed'),self.pins)
    def test_manifest(self):
        with self.assertRaisesRegex(ValueError,'manifest mismatch'):kit.verify(self.mutate('manifest.json',b'{}'),self.pins)
    def test_extra_secret(self):
        with self.assertRaisesRegex(ValueError,'inventory mismatch'):kit.verify(self.mutate('poc.env',b'secret',True),self.pins)
    def test_duplicate(self):
        with self.assertRaisesRegex(ValueError,'inventory mismatch'):kit.verify(self.mutate('a.py',b'extra',True),self.pins)
    def test_guide(self):
        with self.assertRaisesRegex(ValueError,'guide mismatch'):kit.verify(self.mutate('README.md',b'changed'),self.pins)

if __name__=='__main__':unittest.main(verbosity=2)
