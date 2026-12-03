import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

PROBE = Path(__file__).with_name("verify-e17-image-imports.py")
RUN = """
import json, pathlib, runpy, sys, types
verify = runpy.run_path(sys.argv[1])["verify"]
if sys.argv[3] == "shadow":
    obj = types.ModuleType("policy.lab_autonomy")
    obj.__file__ = sys.argv[1]
    obj.marker = 1
    sys.modules[obj.__name__] = obj
print(verify(pathlib.Path(sys.argv[2]), json.load(sys.stdin)))
"""


class ImageImports(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.sources = {
            "kit/entry.py": "raise RuntimeError('kit scripts are parsed, not executed')\n",
            "vertical/recovery_verify.py": "from policy.lab_admission_journal import marker\n",
            "vertical/policy/lab_admission_journal.py": "from .lab_autonomy import marker\n",
            "vertical/policy/lab_autonomy.py": "marker = 1\n",
        }
        for name, source in self.sources.items():
            f = self.root / name
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(source)
        self.report = {"files": {name: hashlib.sha256((self.root / name).read_bytes()).hexdigest()
                                 for name in self.sources}}

    def probe(self, mode="normal"):
        flags = ["-O"] if sys.flags.optimize else []
        return subprocess.run([sys.executable, *flags, "-I", "-B", "-c", RUN, str(PROBE),
                               str(self.root), mode], input=json.dumps(self.report),
                              capture_output=True, text=True, timeout=10)

    def test_recursive_import_origins(self):
        r = self.probe()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(), "3")

    def test_missing_nested_module_rejected(self):
        (self.root / "vertical/policy/lab_autonomy.py").unlink()
        r = self.probe()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("inventory mismatch", r.stderr)

    def test_extra_nested_module_rejected(self):
        (self.root / "vertical/policy/extra.py").write_text("x = 1\n")
        r = self.probe()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("inventory mismatch", r.stderr)

    def test_changed_nested_module_rejected(self):
        (self.root / "vertical/policy/lab_autonomy.py").write_text("marker = 2\n")
        r = self.probe()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("digest mismatch", r.stderr)

    def test_shadowed_import_rejected(self):
        r = self.probe("shadow")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("unexpected module origin", r.stderr)


if __name__ == "__main__":
    unittest.main()
