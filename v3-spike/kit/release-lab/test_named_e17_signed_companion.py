"""Admission-only tests, no daemon or incident replay."""
import json
import unittest
from unittest.mock import patch
from named_e17_signed_companion import admit_images, source_allowed
from named_e17_current_gate import SOURCE, RECEIVER
from full_enterprise_producer_pins import NAMED_SOURCE, NAMED_RECEIVER
class Tests(unittest.TestCase):
    def test_exact_images(self):
        ref="127.0.0.1:15080/aiops-v3/n8n@sha256:"+"a"*64
        engine="sha256:"+"b"*64
        inputs={"n8n":{"reference":ref,"engine_image_id":engine}}
        def docker(*a):
            self.assertEqual(a,("image","inspect",ref))
            return json.dumps([{"RepoDigests":[ref],"Id":engine,"Os":"linux","Architecture":"amd64"}])
        self.assertEqual(admit_images(docker,inputs,("n8n",),"c"*40),inputs)
        with self.assertRaises(ValueError):admit_images(docker,inputs,("glpi",),"c"*40)
        with self.assertRaises(ValueError):admit_images(docker,{"n8n":{**inputs["n8n"],"reference":"n8nio/n8n:latest"}},("n8n",),"c"*40)


class SourceProfileTests(unittest.TestCase):
    def allowed(self, source, receiver, profile=None, *, cold="1", consoles="1", signed=True, checkout=None):
        env = {"GITHUB_REF_NAME":receiver, "E17_SIGNED_COLD":cold, "E17_SIGNED_CONSOLES":consoles}
        if profile is not None:
            env["E17_SIGNED_PROFILE"] = profile
        if checkout is not None:
            env["GITHUB_SHA"] = checkout
        with patch.dict("os.environ", env, clear=True):
            return source_allowed(source, signed)

    def test_exact_current_tuple(self):
        self.assertTrue(self.allowed(SOURCE, RECEIVER, "current"))

    def test_historical_default_preserved(self):
        self.assertTrue(self.allowed(NAMED_SOURCE, NAMED_RECEIVER))
        self.assertTrue(self.allowed(NAMED_SOURCE, NAMED_RECEIVER, "historical"))

    def test_crossed_and_unknown_profiles(self):
        for source, receiver, profile in (
            (SOURCE, RECEIVER, None), (SOURCE, NAMED_RECEIVER, "current"),
            (NAMED_SOURCE, RECEIVER, "current"), (SOURCE, RECEIVER, "historical"),
            (SOURCE, RECEIVER, "auto"), (SOURCE, "foreign", "current"),
            (NAMED_SOURCE, NAMED_RECEIVER, "current"),
        ):
            with self.subTest(source=source, receiver=receiver, profile=profile):
                self.assertFalse(self.allowed(source, receiver, profile))

    def test_explicit_cold_and_console_mode(self):
        self.assertFalse(self.allowed(SOURCE, RECEIVER, "current", cold="0"))
        self.assertFalse(self.allowed(SOURCE, RECEIVER, "current", consoles="0"))

    def test_unsigned_archive_unchanged(self):
        archive = "archive/v3-e17-glpi-native-live-20261209"
        self.assertTrue(self.allowed(SOURCE, archive, signed=False, checkout=SOURCE))
        self.assertFalse(self.allowed(SOURCE, archive, signed=False, checkout=NAMED_SOURCE))
        self.assertFalse(self.allowed(SOURCE, RECEIVER, "current", signed=False, checkout=SOURCE))
