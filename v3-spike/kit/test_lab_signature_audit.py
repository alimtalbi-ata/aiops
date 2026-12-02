import subprocess
from pathlib import Path
import tempfile
import unittest
from lab_signature_audit import check_signature,archive_hash
from lab_product_gap_audit import digest

class LabSignatureTests(unittest.TestCase):
    def test_ephemeral_ed25519_and_mutations(self):
        with tempfile.TemporaryDirectory() as root:
            p=Path(root)
            subprocess.run(["openssl","genpkey","-algorithm","ED25519","-out",str(p/"key.pem")],check=True,capture_output=True)
            subprocess.run(["openssl","pkey","-in",str(p/"key.pem"),"-pubout","-outform","DER","-out",str(p/"public.der")],check=True,capture_output=True)
            raw=b'{"production_authorized":false}'
            (p/"message").write_bytes(raw)
            subprocess.run(["openssl","pkeyutl","-sign","-inkey",str(p/"key.pem"),"-rawin","-in",str(p/"message"),"-out",str(p/"signature")],check=True,capture_output=True)
            key=(p/"public.der").read_bytes();sig=(p/"signature").read_bytes()
            check_signature(raw,sig,key)
            for m,s,k in ((raw+b" ",sig,key),(raw,bytes([sig[0]^1])+sig[1:],key),(raw,sig,key[:-1]),(raw,sig[:-1],key)):
                with self.subTest(lengths=(len(m),len(s),len(k))),self.assertRaises(ValueError):
                    check_signature(m,s,k)
    def test_archive_digest_binding(self):
        with tempfile.TemporaryDirectory() as root:
            p=Path(root)/"archive.zip";p.write_bytes(b"fixture")
            archive_hash(p,digest(b"fixture"))
            for expected in ("sha256:"+"f"*64,"unverified"):
                with self.assertRaises(ValueError):archive_hash(p,expected)
if __name__=="__main__":unittest.main()
