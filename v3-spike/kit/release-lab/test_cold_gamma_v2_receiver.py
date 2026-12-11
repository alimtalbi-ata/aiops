"""Offline branch, pin and cold receiver boundary guards; no Docker execution."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import cold_gamma_v2_receiver as v2

PINS=Path(__file__).resolve().parents[3]/".github/lab-pins/gamma-status-v2-8fd050c6.json"
BASE={"GITHUB_ACTIONS":"true","RUNNER_ENVIRONMENT":"github-hosted","GITHUB_REPOSITORY":"alimtalbi-ata/aiops",
      "GITHUB_REF_NAME":v2.RECEIVER_BRANCH,"GITHUB_RUN_ATTEMPT":"1","GITHUB_SHA":"b"*40}

class ExactCold(unittest.TestCase):
    def checked(self,pins=PINS,env=None,checkout=None):
        with patch.dict(os.environ, BASE if env is None else env,clear=True), \
             patch.object(v2.subprocess,"check_output",return_value=(checkout or BASE["GITHUB_SHA"])+"\n"), \
             patch.object(v2.COLD,"readback") as readback:
            v2.launch(pins)
            return readback.call_args

    def test_exact_v2(self):
        c=self.checked()
        self.assertEqual(c.kwargs,dict(source=v2.IDENTITY[0],producer_run=48757664463,
                                     branch=v2.RECEIVER_BRANCH,named_e17=True))
        self.assertEqual(c.args[0].archive_sha,"sha256:9925dc5a08da293b042e4323e9c8634e0cc3d8cfb3b2dc0463be50c36632aff7")

    def test_foreign_context(self):
        for k,bad in (("GITHUB_REF_NAME","wrong"),("GITHUB_RUN_ATTEMPT","2"),
                      ("RUNNER_ENVIRONMENT","self-hosted"),("GITHUB_REPOSITORY","foreign/repo")):
            with self.subTest(key=k),self.assertRaisesRegex(ValueError,"disposable"):
                self.checked(env={**BASE,k:bad})
        with self.assertRaisesRegex(ValueError,"checkout"):
            self.checked(checkout="c"*40)

    def test_pin_changed(self):
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/"pins.json"
            f.write_bytes(PINS.read_bytes()+b" ")
            with self.assertRaisesRegex(ValueError,"changed V2"):
                self.checked(f)

    def test_historical_profiles_remain_exact(self):
        with patch.object(v2.COLD,"readback") as readback:
            for named,source,run,branch in (
                (False,v2.COLD.SOURCE,v2.COLD.PRODUCER_RUN,v2.COLD.BRANCH),
                (True,v2.COLD.NAMED_SOURCE,v2.COLD.NAMED_RUN,v2.COLD.NAMED_RECEIVER)):
                args=type("Args",(),{"named_e17":named})()
                v2.COLD.main(args)
                self.assertEqual(readback.call_args.kwargs,dict(source=source,producer_run=run,branch=branch,named_e17=named))

if __name__=="__main__":
    unittest.main()
