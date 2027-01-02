"""Offline screening of verified archived replies and redaction of client failures."""
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import gamma_horizon as app
from poc_capacity_autonomy_smoke import failure_phase, PHASES


class Review(unittest.TestCase):
    def test_terminal_code_only(self):
        for phase in PHASES:
            msg="POC command failed: CAPACITY_DEMO_"+phase
            for suffix in ("","\n","\r\n"):
                for preamble in ("","Container stopped\n","private details\r\n"):
                    self.assertEqual(failure_phase(2,preamble+msg+suffix),"CAPACITY_DEMO_"+phase)

    def test_never_echo_unknown_or_intermediate_text(self):
        line="POC command failed: CAPACITY_DEMO_RESTART"
        for code,msg in ((0,line),(1,line),(2,None),(2,""),(2,line+" extra"),
                         (2,line+"\nmore"),(2,line+"\n\n"),(2,line+"_PRIVATE"),
                         (2,"fake "+line),(2,"POC command failed: CAPACITY_DEMO_PRIVATE")):
            self.assertEqual(failure_phase(code,msg),"CLIENT_DEMO_FAILED")

    def test_pair_without_label(self):
        wire=dict(signals={"a":{"phase":"baseline"},"b":{"phase":"incident"}},choices={"1":"A","2":"B"})
        def receipt(**changes):
            a=dict(choice="1",root_cause="UNKNOWN",signals=["b","a"])
            return dict(status="RECEIVED",answer={**a,**changes})
        def screen(other,local="A"):
            return app.screen_pair(receipt(),other,wire,local)
        self.assertEqual(screen(receipt()),"MATCH")
        self.assertEqual(screen(receipt(),None),"SCOPE")
        self.assertEqual(screen(receipt(),"B"),"SCOPE")
        self.assertEqual(screen(receipt(choice="2")),"ORDER")
        self.assertEqual(screen(receipt(root_cause="ASSERTED")),"CAUSE")
        self.assertEqual(screen(dict(status="REJECTED",answer={})),"INVALID")
        self.assertEqual(screen(dict(status="RECEIVED",answer={"abstain":True})),"ABSTAIN")
        for refs in (["a","a"],["a"],["b","a","log"],["b","foreign"]):
            self.assertEqual(screen(receipt(signals=refs)),"CITATIONS")
        del wire["signals"]["b"]
        self.assertEqual(screen(receipt()),"MISSING")

    def test_archived_first_votes(self):
        with TemporaryDirectory() as out:
            app.replay(Path(out),"8"*40)
            data=app.read(Path(out)/"triage.json")
            rows=list(data["study"]["results"].values())
            self.assertEqual(Counter(r["screening"]["CRITIC"] for r in rows),
                             dict(CITATIONS=5,ORDER=5,MATCH=5,SCOPE=1))
            self.assertEqual(Counter(r["screening"]["ANALYST"] for r in rows),dict(CAUSE=10,INVALID=6))
            for r in rows:
                if r["screening"]["CRITIC"]=="MATCH":
                    for mode in ("full","rotation"):
                        self.assertEqual(r["roles"]["CRITIC"][mode]["verdict"],"ALIGNED")
            self.assertFalse(data["action_authorized"])
