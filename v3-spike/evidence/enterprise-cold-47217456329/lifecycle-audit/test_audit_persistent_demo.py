import json
from pathlib import Path
import tempfile
import unittest
import zipfile
from audit_persistent_demo import audit, sha

ORIGINAL=Path(__file__).parent/'github-actions-artifact-15838120932.zip'

class AuditTests(unittest.TestCase):
    def mutate(self, suffix, transform, message):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/'mutation.zip'
            with zipfile.ZipFile(ORIGINAL) as src,zipfile.ZipFile(out,'w',compression=zipfile.ZIP_DEFLATED) as dst:
                for name in src.namelist():
                    raw=src.read(name)
                    if name.endswith(suffix): raw=transform(raw)
                    dst.writestr(name,raw)
            with self.assertRaisesRegex(ValueError,message):audit(out,sha(out.read_bytes()))
    def test_exact(self):
        r=audit(ORIGINAL);self.assertEqual(r['start'],'FAIL');self.assertFalse(r['persistent_lifecycle_qualified']);self.assertEqual(r['png_hashes_and_dimensions_verified'],81)
    def test_wrong_archive(self):
        with self.assertRaisesRegex(ValueError,'archive identity'):audit(ORIGINAL,'0'*64)
    def test_forged_start(self):
        self.mutate('/start.json',lambda b:json.dumps({'result':'PASS','production_authorized':False}).encode(),'unexpected start verdict')
    def test_forged_status(self):
        self.mutate('/status.json',lambda b:json.dumps({**json.loads(b),'catalogs_verified':14}).encode(),'status coverage')
    def test_changed_capture(self):
        with zipfile.ZipFile(ORIGINAL) as z: name=next(n for n in z.namelist() if n.endswith('.png'))
        self.mutate(name,lambda b:b[:-1]+bytes([b[-1]^1]),'capture hash')

if __name__=='__main__':unittest.main(verbosity=2)
