"""Offline replacement for live metadata: no staged receiver on altered ZIPs."""
from hashlib import sha256
from pathlib import Path
import tempfile
import unittest

from stage_gamma_v2_retained import NAMES, check_originals, private_dir, stage


class Originals(unittest.TestCase):
    def test_hash_and_inventory(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            pins={"artifacts":{}}
            for i,n in enumerate(NAMES):
                data=f"fixture-{i}".encode()
                (root/(n+".zip")).write_bytes(data)
                pins["artifacts"][n]={"size_in_bytes":len(data),"digest":"sha256:"+sha256(data).hexdigest(),
                                      "expires_at":"2000-01-01T00:00:00Z"}
            check_originals(root,pins)
            f=root/(NAMES[1]+".zip")
            original=f.read_bytes()
            f.write_bytes(original[:-1]+b"x")
            with self.assertRaises(ValueError): check_originals(root,pins)
            f.unlink()
            f.symlink_to(root/(NAMES[0]+".zip"))
            with self.assertRaises(OSError): check_originals(root,pins)

    def test_private_and_pin_gate(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            original=p/"inputs"; original.mkdir(mode=0o700)
            receiver=p/"receiver"; receiver.mkdir(mode=0o700)
            pins=p/"pins"; pins.write_text("{}")
            private_dir(original)
            with self.assertRaises(ValueError): stage(pins,original,receiver)
            self.assertEqual(list(receiver.iterdir()),[])
            original.chmod(0o755)
            with self.assertRaises(ValueError): private_dir(original)
