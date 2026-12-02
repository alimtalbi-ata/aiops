"""Static lifecycle regression: no Datacenter read after terminal restore."""
import ast
import unittest
from pathlib import Path


class DatacenterOrderTests(unittest.TestCase):
    def test_datacenter_before_terminal_restore(self):
        tree = ast.parse(Path(__file__).with_name("e17-runtime-ci.py").read_text())
        gates = {}
        for node in ast.walk(tree):
            if isinstance(node, ast.If):
                for call in ast.walk(node.test):
                    if isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute) and call.func.attr == "getenv" and call.args and isinstance(call.args[0], ast.Constant):
                        gates.setdefault(call.args[0].value, []).append(node.lineno)
        dc = gates["V3_DATACENTER_OCI_CHECK"]
        self.assertEqual(len(dc), 1)
        for key in ("V3_PG_RESTORE_CHECK", "V3_TEMPORAL_RESTORE_CHECK"):
            self.assertLess(dc[0], min(gates[key]))
