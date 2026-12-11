"""Offline staging guard tests. These fixtures cannot pass the binary pin gate."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import stage_gamma_v2_originals as m
from full_enterprise_producer_pins import NAMES

PINS=Path(__file__).resolve().parents[3]/".github/lab-pins/gamma-status-v2-8fd050c6.json"
SUPPORT=("proof/auth/manifest.json","proof/auth/manifest.sig","proof/auth/public.der","proof/receipt.json",
         "bundle/full-enterprise-bom.json","bundle/enterprise-console-bom.json","bundle/business-addon-bom.json",
         "bundle/console-distribution-manifest.json")

class V2Stage(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base=Path(tmp.name)
        self.root=base/"root";self.root.mkdir(mode=0o700)
        self.zip_dir=base/"zip";self.zip_dir.mkdir(mode=0o700)
        self.run=base/"run.json";self.run.write_text('{"workflow_id":445877760}')
        self.listing=base/"list.json";self.listing.write_text('{}')
        with ZipFile(self.zip_dir/(NAMES[0]+".zip"),"w") as a:
            for name in SUPPORT:
                a.writestr(name,b"fixture")

    def call(self,pins=PINS):
        return m.stage(pins,self.run,self.listing,self.zip_dir,self.root)

    def test_refuse_workflow_before_extract(self):
        self.run.write_text('{"workflow_id":1}')
        with self.assertRaisesRegex(ValueError,"workflow"):
            self.call()
        self.assertFalse(any(self.root.iterdir()))

    def test_refuse_changed_pins(self):
        pins=self.run.with_name("fake.json")
        pins.write_bytes(PINS.read_bytes()+b" ")
        with self.assertRaisesRegex(ValueError,"changed V2 pins"):
            self.call(pins)
        self.assertFalse(any(self.root.iterdir()))

    def test_preserve_layout_and_refuse_invalid_payload(self):
        oci=self.zip_dir/(NAMES[1]+".zip")
        with patch.object(m,"_verify_for_exact_producer",return_value={"stage":"ZIP_BYTES_VERIFIED"}) as gate:
            with ZipFile(oci,"w") as a:
                a.writestr("not-content.tar",b"fixture")
            with self.assertRaisesRegex(ValueError,"OCI member"):
                self.call()
            self.assertFalse(any(self.root.iterdir()))
            with ZipFile(oci,"w") as a:
                a.writestr("content.tar",b"fixture")
            self.call()
            self.assertEqual(gate.call_args.args[3],m.IDENTITY)
            self.assertEqual(gate.call_args.kwargs["zip_dir"],self.zip_dir)
        self.assertEqual((self.root/"receiver-archive"/"content.tar").read_bytes(),b"fixture")
        self.assertEqual((self.root/"receiver-inbox"/"proof/auth/manifest.sig").read_bytes(),b"fixture")

if __name__=="__main__":
    unittest.main()
