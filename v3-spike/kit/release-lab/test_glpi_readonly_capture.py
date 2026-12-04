"""Only the explicit lab login may forward a browser POST."""
from pathlib import Path
from runpy import run_path
import unittest

ROUTE=run_path(str(Path(__file__).resolve().parents[1]/"multiconsole/glpi-capture.py"))["route_policy"]
HOST="127.0.0.1:48900"
BASE="http://"+HOST


class GlpiCaptureBoundary(unittest.TestCase):
    def test_exact_login_and_read_only_forwarding(self):
        for url,method,phase,seen,expected in (
            (BASE+"/index.php","POST","login",0,"LOGIN"),
            (BASE+"/index.php","POST","login",1,"BLOCK_LOCAL"),
            (BASE+"/front/ticket.form.php","GET","read",1,"READ"),
            (BASE+"/front/ticket.form.php","POST","read",1,"BLOCK_LOCAL"),
            (BASE+"/front/login.php","POST","read",1,"BLOCK_LOCAL"),
            (BASE+"/front/ticket.form.php","DELETE","read",1,"BLOCK_LOCAL"),
            (BASE+"/ajax/read.php","POST","read",1,"BLOCK_LOCAL"),
            ("https://example.test/","GET","read",1,"BLOCK_NONLOCAL"),
            ("https://"+HOST+"/","GET","read",1,"BLOCK_NONLOCAL"),
        ):
            with self.subTest(method=method,phase=phase,seen=seen):
                self.assertEqual(ROUTE(url,method,HOST,phase,True,seen),expected)
