import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

spec=importlib.util.spec_from_file_location("audit",Path(__file__).with_name("prepare-audit.py"))
audit=importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)

class CliEnvelopeTest(unittest.TestCase):
    def decode(self, raw):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"output.json"
            p.write_bytes(raw)
            return audit.execution_document(p)

    def test_pure_json(self):
        obj={"data":{"resultData":{"runData":{}}}}
        self.assertEqual(self.decode(json.dumps(obj,indent=2).encode()),obj)

    def test_startup_noise(self):
        obj={"data":{"resultData":{"runData":{}}}}
        self.assertEqual(self.decode(b"\x1b[33mstartup notice\x1b[0m\n"+json.dumps(obj,indent=2).encode()+b"\nshutdown\n"),obj)

    def test_ambiguous_envelopes(self):
        raw=b'{"data":{"resultData":{}}}\n'
        with self.assertRaises(RuntimeError):
            self.decode(raw+raw)

    def test_log_only_or_empty(self):
        for raw in (b"",b'{"message":"startup"}\n',b"not JSON"):
            with self.assertRaises(RuntimeError):
                self.decode(raw)
