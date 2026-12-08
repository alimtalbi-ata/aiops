import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

spec=importlib.util.spec_from_file_location("audit",Path(__file__).with_name("prepare-audit.py"))
audit=importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)

class GatewaySequenceTest(unittest.TestCase):
    def decode(self, rows):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            for name, content in zip(("0","1","2","3","1-repeat"),rows,strict=True):
                (root/("gateway-"+name+".log")).write_text(content)
            return audit.gateway_sequence(root)

    def test_exact_cumulative_sequence(self):
        lines=["V3_N8N_GATEWAY_RECEIPT "+json.dumps({"n":n})+"\n" for n in (1,2,3,1)]
        self.assertEqual(self.decode(["".join(lines[:i]) for i in range(5)]),[{"n":1},{"n":2},{"n":3},{"n":1}])

    def test_extra_receipt_rejected(self):
        line='V3_N8N_GATEWAY_RECEIPT {"n":1}\n'
        with self.assertRaises(RuntimeError):
            self.decode(["",line*2,line*2,line*3,line*4])

    def test_changed_prefix_rejected(self):
        line='V3_N8N_GATEWAY_RECEIPT {"n":1}\n'
        other='V3_N8N_GATEWAY_RECEIPT {"n":2}\n'
        with self.assertRaises(RuntimeError):
            self.decode(["",line,other+line,line*3,line*4])

    def test_unexpected_output_rejected(self):
        with self.assertRaises(RuntimeError):
            self.decode(["startup\n","","","",""])
