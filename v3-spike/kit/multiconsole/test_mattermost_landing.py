"""The browser CTA can only return the disposable native client to /login."""
from pathlib import Path
from runpy import run_path
import unittest

choose=run_path(str(Path(__file__).with_name("mattermost-capture.py")))["browser_login_target"]
ORIGIN="http://127.0.0.1:18065"
LANDING=ORIGIN+"/landing#/login"


class NativeLandingTest(unittest.TestCase):
    def test_native_cta(self):
        for href in ("/login",ORIGIN+"/login"):
            self.assertEqual(choose(LANDING,href,ORIGIN),ORIGIN+"/login")

    def test_unsafe_targets_are_rejected(self):
        values=((LANDING,"//example.test/login"),(LANDING,"/login?redirect_to=//example.test"),
                (LANDING,"mattermost://example.test"),(LANDING,"/signup_user_complete"),
                (ORIGIN+"/landing#//example.test","/login"),(ORIGIN+"/other#/login","/login"),
                (LANDING,"/login#x"),(LANDING,"/login\n"),(LANDING,None))
        for page,href in values:
            with self.subTest(page=page,href=href),self.assertRaises(RuntimeError):
                choose(page,href,ORIGIN)
