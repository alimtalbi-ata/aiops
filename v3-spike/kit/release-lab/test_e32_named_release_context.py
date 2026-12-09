"""Only the explicit named receiver can bind the new release."""
import os
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from e32_named_release_context import selected,bind,NAMED_SOURCE,NAMED_RUN,NAMED_RECEIVER

ENV={"E32_SIGNED_NAMED_RELEASE":"1","GITHUB_ACTIONS":"true",
     "RUNNER_ENVIRONMENT":"github-hosted","GITHUB_RUN_ATTEMPT":"1",
     "GITHUB_REPOSITORY":"alimtalbi-ata/aiops","GITHUB_REF_NAME":NAMED_RECEIVER,
     "E32_SIGNED_EXPECTED_SOURCE_SHA":NAMED_SOURCE,
     "E32_SIGNED_EXPECTED_PRODUCER_RUN":str(NAMED_RUN)}

class Tests(unittest.TestCase):
    def test_exact_profile_and_no_fallback(self):
        self.assertFalse(selected({}))
        self.assertTrue(selected(ENV))
        for key in ENV:
            with self.subTest(key=key):
                with self.assertRaises(ValueError):selected({**ENV,key:"foreign"})
    def test_admit_uses_named_scope_without_mutating_legacy(self):
        calls=[]
        def admit(root,args,**kw):
            calls.append((root,args,kw))
            return "checked"
        old=SimpleNamespace(ROOT="root",SOURCE="legacy",PRODUCER_RUN=1,
                            docker=lambda *args:None,admit=admit)
        with patch.dict(os.environ,ENV,clear=True):
            named=bind(old)
            self.assertEqual(named.admit("root","args"),"checked")
            with self.assertRaises(ValueError):named.admit("foreign","args")
        self.assertEqual(calls,[("root","args",{"source":NAMED_SOURCE,"named_e17":True})])
        self.assertEqual((old.SOURCE,old.PRODUCER_RUN),("legacy",1))
