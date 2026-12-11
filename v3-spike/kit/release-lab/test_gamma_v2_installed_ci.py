"""Offline regression: exact pins and single publication across restart/expiry."""
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from gamma_v2_base_identity import base_identity
from gamma_v2_installed_ci import observe_lifecycle

PINS=Path(__file__).resolve().parents[3]/".github/lab-pins/gamma-status-v2-8fd050c6.json"

class NativeSequence(unittest.TestCase):
    def exercise(self,replace=False):
        calls=[]
        stamp="2026-12-11T12:00:00+00:00"
        fresh={"http":200,"container":"one","snapshot":"same"}
        def life(op): calls.append(op)
        def publish():
            calls.append("publish")
            return {"collected_at":stamp}
        def inspect(at,stage,previous=None):
            self.assertEqual(at,stamp)
            if stage=="expired":
                self.assertEqual(previous,fresh)
                calls.append("expired")
                return {"http":503}
            calls.append("fresh")
            return ({**fresh,"container":"foreign"} if replace and "start" in calls else fresh)
        def pause(seconds):
            self.assertEqual(seconds,282)
            calls.append("wait")
        rows=observe_lifecycle(life,publish,inspect,lambda:datetime(2026,12,11,12,0,20,tzinfo=timezone.utc),pause)
        self.assertEqual(calls,["install","publish","fresh","stop","start","fresh","wait","expired"])
        self.assertEqual([x["http"] for x in rows],[200,200,503])

    def test_native_sequence(self):
        self.exercise()

    def test_replaced_project_refused(self):
        with self.assertRaisesRegex(ValueError,"persistent restart"):
            self.exercise(replace=True)

    def test_pins_exact(self):
        s,p=base_identity(Path("unused"),v2_pins=PINS)
        self.assertEqual(s,"8fd050c67ed059822dc1efcad6e01b79d519ace1")
        self.assertTrue(p.archive_sha.startswith("sha256:9925dc5"))
        with TemporaryDirectory() as d:
            wrong=Path(d)/"pins.json"
            wrong.write_bytes(PINS.read_bytes()+b" ")
            with self.assertRaisesRegex(ValueError,"foreign V2 pins"):
                base_identity(Path("unused"),v2_pins=wrong)
