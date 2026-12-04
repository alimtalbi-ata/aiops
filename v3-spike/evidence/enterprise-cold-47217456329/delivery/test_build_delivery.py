import json
from pathlib import Path
import tempfile
import unittest
import warnings
import zipfile
import build_delivery as d


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name)
        self.inputs=self.root/'inputs';self.inputs.mkdir();self.out=self.root/'out.zip';self.pins={}
        for name in ('tools.zip','payload.zip','support.zip','proof.zip'):
            p=self.inputs/name;p.write_bytes(name.encode()*30);self.pins[name]=(p.stat().st_size,d.sha(p))
    def build(self):return d.build(self.inputs,self.out,self.pins)
    def alter(self,name,raw,extra=False):
        self.build();p=self.root/'modified.zip'
        with zipfile.ZipFile(self.out) as z,zipfile.ZipFile(p,'w') as w:
            for i in z.infolist():w.writestr(i,raw if not extra and i.filename==name else z.read(i))
            if extra:
                with warnings.catch_warnings():warnings.simplefilter('ignore');w.writestr(d.entry(name),raw)
        return p
    def test_exact(self):
        r=self.build();self.assertEqual(r,d.verify(self.out,self.pins));self.assertFalse(r['runtime_qualified']);self.assertEqual(r['files'],4)
    def test_deterministic(self):
        self.build();p=self.root/'second.zip';d.build(self.inputs,p,self.pins);self.assertEqual(d.sha(self.out),d.sha(p))
    def test_changed_input(self):
        p=self.inputs/'payload.zip';p.write_bytes(b'x'*p.stat().st_size)
        with self.assertRaisesRegex(ValueError,'input trust'):self.build()
        self.assertFalse(self.out.exists())
    def test_no_overwrite(self):
        self.out.write_bytes(b'keep')
        with self.assertRaisesRegex(ValueError,'output already'):self.build()
        self.assertEqual(self.out.read_bytes(),b'keep')
    def test_foreign_member(self):
        with self.assertRaisesRegex(ValueError,'inventory'):d.verify(self.alter('poc.env',b'secret',True),self.pins)
    def test_duplicate(self):
        with self.assertRaisesRegex(ValueError,'inventory'):d.verify(self.alter('tools.zip',b'other',True),self.pins)
    def test_manifest(self):
        with self.assertRaisesRegex(ValueError,'manifest mismatch'):d.verify(self.alter('distribution-manifest.json',b'{}'),self.pins)
    def test_changed_member(self):
        with self.assertRaisesRegex(ValueError,'member digest'):d.verify(self.alter('tools.zip',b'x'*self.pins['tools.zip'][0]),self.pins)

if __name__=='__main__':unittest.main(verbosity=2)
