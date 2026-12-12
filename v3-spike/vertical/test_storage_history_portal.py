"""Actual local GAMMA HTTP read, with a recorded mock-model receipt."""
import unittest
from contextlib import closing
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import patch
from threading import Thread
from urllib.request import urlopen,Request
from urllib.error import HTTPError
from ai_invocation_ledger import InvocationLedger
from enterprise_clock import EnterpriseClock
from http_demo import server
from test_storage_p2_ledger import fresh,challenge,A,C

class StoragePortalTests(unittest.TestCase):
    def test_explicit_read_only_history_and_foreign_selection(self):
        with TemporaryDirectory() as root:
            data=fresh()
            ledger=InvocationLedger(root)
            with patch("dual_model_advisory.call",side_effect=challenge):
                result=ledger.execute_storage(lambda:data,A,C)
            clock=EnterpriseClock.open_historical(Path(root))
            with self.assertRaises(ValueError):server(storage_history_clock=ledger.clock)
            with server(storage_history_clock=clock) as http,patch("dual_model_advisory.call",side_effect=AssertionError("unexpected inference")):
                t=Thread(target=http.serve_forever,daemon=True);t.start()
                self.addCleanup(t.join,5)
                try:
                    origin="http://127.0.0.1:%d"%http.server_port
                    with urlopen(origin+"/",timeout=5) as response:
                        self.assertIn(b"/storage/history",response.read())
                    with urlopen(origin+"/storage/history?run_id="+result["run_id"],timeout=5) as response:
                        html=response.read().decode()
                        for text in ("DISPUTED","1800 s","RPO 60 s","CHALLENGE_CANDIDATE","Operational DENY",
                                     result["record_sha256"],"Potential Twin exposure","NODE-CI-ENT-APP-PAY"):
                            self.assertIn(text,html)
                        self.assertEqual(response.headers["Cache-Control"],"no-store")
                    for path,code in (("/storage/history?run_id=RUN-AAAAAAAAAAAAAAAA",503),
                                      ("/storage/history?run_id=bad",400)):
                        with self.assertRaises(HTTPError) as err:urlopen(origin+path,timeout=5)
                        self.assertEqual(err.exception.code,code)
                    with self.assertRaises(HTTPError) as err:urlopen(Request(origin+"/storage/history",headers={"Origin":"http://foreign.invalid"}),timeout=5)
                    self.assertEqual(err.exception.code,403)
                finally:http.shutdown()
            with closing(clock.connect()) as db:
                self.assertEqual(db.execute("SELECT COUNT(*) FROM ai_storage_review_attempts").fetchone()[0],1)

    def test_disabled_default(self):
        with server() as http:
            t=Thread(target=http.serve_forever,daemon=True);t.start()
            try:
                with self.assertRaises(HTTPError) as err:urlopen("http://127.0.0.1:%d/storage/history"%http.server_port,timeout=5)
                self.assertEqual(err.exception.code,404)
            finally:http.shutdown();t.join(5)
