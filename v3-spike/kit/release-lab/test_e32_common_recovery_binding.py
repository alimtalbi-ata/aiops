"""Fail closed unless the exact new LAB receiver is dedicated to one non-recovery outcome."""
import unittest
from unittest.mock import patch
from common_oci_cold_receiver import E32_RECOVERY_BRANCH, IDENTITY
from e32_named_release_context import common_selected, markers, pins_name, selected
ENV={"E32_SIGNED_COMMON_RELEASE":"1","E32_SIGNED_NAMED_RELEASE":"0",
     "GITHUB_ACTIONS":"true","RUNNER_ENVIRONMENT":"github-hosted","GITHUB_RUN_ATTEMPT":"1",
     "GITHUB_REPOSITORY":"alimtalbi-ata/aiops","GITHUB_REF_NAME":E32_RECOVERY_BRANCH,
     "E32_SIGNED_EXPECTED_SOURCE_SHA":IDENTITY[0],"E32_SIGNED_EXPECTED_PRODUCER_RUN":str(IDENTITY[1]),
     "E32_SIGNED_EXPECTED_VERDICT":"NOT_RECOVERED"}

class Tests(unittest.TestCase):
    def test_exact_common_gate(self):
        self.assertFalse(selected({}))
        self.assertTrue(common_selected(ENV))
        with self.assertRaises(ValueError):
            selected({**ENV,"E32_SIGNED_EXPECTED_VERDICT":"RECOVERED"})
        for key in ENV:
            with self.subTest(key=key):
                with self.assertRaises(ValueError):
                    selected({**ENV,key:"invalid"})
        with patch.dict("os.environ",ENV,clear=True):
            self.assertEqual(pins_name(),"common-oci-5fcc6c3e.json")
            self.assertEqual(set(markers()),{"NOT_RECOVERED"})
