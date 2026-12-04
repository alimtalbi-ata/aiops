"""Negative checks using the original signed ZIPs (metadata only, no OCI payload)."""
import hashlib
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import zipfile
import enterprise_restore_inputs as gate

SUPPORT = Path(__file__).parent / 'github-actions-artifact-15780556061.zip'
PROOF = Path(__file__).parent / 'github-actions-artifact-15781106658.zip'

class RestoreInputTests(unittest.TestCase):
    def test_metadata(self):
        report=gate.verify(SUPPORT,PROOF)
        self.assertEqual(report['result'],'PASS_METADATA_ONLY')
        self.assertEqual((report['images'],report['support_files'],report['spdx_package_entries']),(13,42,2490))
        self.assertFalse(report['payload_verified'])
        self.assertFalse(report['registry_written'])
    def test_wrong_support(self):
        with self.assertRaisesRegex(ValueError,'ZIP trust digest mismatch'): gate.verify(PROOF,PROOF)
    def test_wrong_proof(self):
        with self.assertRaisesRegex(ValueError,'ZIP trust digest mismatch'): gate.verify(SUPPORT,SUPPORT)
    def test_wrong_payload(self):
        with self.assertRaisesRegex(ValueError,'ZIP trust digest mismatch'): gate.verify(SUPPORT,PROOF,SUPPORT)
    def test_wrong_key(self):
        with patch.dict(gate.TRUST,{'key':'0'*64}):
            with self.assertRaises(subprocess.CalledProcessError): gate.verify(SUPPORT,PROOF)
    def test_wrong_source(self):
        with patch.object(gate,'SOURCE','0'*40):
            with self.assertRaises(subprocess.CalledProcessError): gate.verify(SUPPORT,PROOF)
    def test_modified_signature_even_with_zip_hash(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'modified.zip'
            with zipfile.ZipFile(PROOF) as z, zipfile.ZipFile(p,'w',compression=zipfile.ZIP_DEFLATED) as out:
                for name in z.namelist():
                    raw=z.read(name)
                    if name=='auth/manifest.sig': raw=bytes([raw[0]^1])+raw[1:]
                    out.writestr(name,raw)
            with patch.dict(gate.TRUST,{'proof_zip':gate.sha(p)}):
                with self.assertRaises(subprocess.CalledProcessError): gate.verify(SUPPORT,p)
    def test_modified_sbom_even_with_zip_hash(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'modified.zip'
            with zipfile.ZipFile(PROOF) as z, zipfile.ZipFile(p,'w',compression=zipfile.ZIP_DEFLATED) as out:
                for name in z.namelist():
                    raw=z.read(name)
                    if name=='sbom/core.spdx.json': raw+=b' '
                    out.writestr(name,raw)
            with patch.dict(gate.TRUST,{'proof_zip':gate.sha(p)}):
                with self.assertRaises(subprocess.CalledProcessError): gate.verify(SUPPORT,p)
if __name__=='__main__': unittest.main(verbosity=2)
