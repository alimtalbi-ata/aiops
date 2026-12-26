"""Regression fence for the owner journal's Verify entrypoint."""
import ast
import unittest
from pathlib import Path


class EnterpriseProxyVerifyContract(unittest.TestCase):
    def test_owner_verify_entrypoint_exists(self):
        root = Path(__file__).resolve().parent
        tree = ast.parse((root / 'recovery_verify.py').read_text())
        functions = [n for n in tree.body if isinstance(n, ast.FunctionDef)
                     and n.name == 'verify_enterprise_proxy_fixture']
        self.assertEqual(len(functions), 1)
        self.assertEqual([a.arg for a in functions[0].args.kwonlyargs], ['journal', 'args'])
        journal = ast.parse((root / 'enterprise_proxy_admission_journal.py').read_text())
        self.assertTrue(any(isinstance(n, ast.ImportFrom) and n.module == 'recovery_verify'
                            and any(a.name == functions[0].name for a in n.names)
                            for n in ast.walk(journal)))


if __name__ == '__main__':
    unittest.main()
