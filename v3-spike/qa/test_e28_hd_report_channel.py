"""Integration test of the report stream using the actual wrapper and a stub browser.
No product, real Chromium, or Policy execution is claimed.
"""
import json
from contextlib import contextmanager
import io
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest

HERE = Path(__file__).resolve().parent
LAB = HERE.parent / "vertical"
WRAPPER = HERE.parent / "kit" / "check-e28-restored-hd.py"
sys.path.insert(0, str(LAB))
SOURCE = "1e1774127f78de0eeb30a74426846f989384fcad"


@contextmanager
def serve(*args):
    yield


def execute(wrapper, browser_exit):
    main = runpy.run_path(wrapper)["main"]
    scope = main.__globals__
    with tempfile.TemporaryDirectory() as work:
        root = Path(work)
        journal = root / "journal"
        journal.write_bytes(b"unchanged")
        stub = root / "check_autonomous_verify_hd.py"
        stub.write_text(
            "import sys\n"
            "print('E28_HD partial restore: fresh refusal verified', flush=True)\n"
            f"sys.exit({browser_exit})\n"
        )
        (root / "check_fixture_set.py").write_text("def check_fixture_set(*a): pass\n")
        report = {"verification": {"original_run_id": "RUN-TEST"}}
        sys.stdin = io.StringIO(json.dumps([report, report]))
        scope.update(
            QA=root,
            os=SimpleNamespace(getuid=lambda: 1000, environ={
                **os.environ,
                "GITHUB_ACTIONS": "true",
                "AIOPS_LAB_AUTONOMY_PROFILE": "E17_DISPOSABLE_LAB_V1",
                "E28_SOURCE_SHA": SOURCE,
            }),
            EnterpriseClock=SimpleNamespace(open_historical=lambda _: SimpleNamespace(path=journal)),
            fixtures=lambda *args: range(6),
            runpy=SimpleNamespace(run_path=lambda _: {
                "Relay": type("Relay", (), {}), "serve": serve, "TOKEN": "fixture",
            }),
        )

        @contextmanager
        def gamma(clock, *args):
            yield f"http://127.0.0.1:{21001+clock}"

        scope["gamma"] = gamma
        main()


class Report(unittest.TestCase):
    def launch(self, path, status):
        return subprocess.run(
            [sys.executable, __file__, str(path), str(status)],
            capture_output=True, text=True, timeout=15
        )

    def test_patch_success_strict_json(self):
        result = self.launch(WRAPPER, 0)
        self.assertEqual(result.returncode, 0, result.stderr)
        receipt = json.loads(result.stdout)
        self.assertEqual(receipt, {
            "result": "PASS", "source_sha": SOURCE, "viewport": [1920,1080],
            "cases": 6, "distinct_conflicts": 3,
            "operational_decision": "DENY", "production_authorized": False,
        })
        self.assertIn("E28_HD partial restore", result.stderr)
        self.assertNotIn("E28_HD", result.stdout)

    def test_patch_failure_no_receipt(self):
        result = self.launch(WRAPPER, 7)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertIn("E28_HD partial restore", result.stderr)
        self.assertIn("CalledProcessError", result.stderr)

    def test_original_contaminates_json(self):
        with tempfile.TemporaryDirectory() as work:
            original = Path(work) / "original.py"
            source = WRAPPER.read_text()
            self.assertEqual(source.count("stdout=sys.stderr"), 1)
            original.write_text(source.replace(", stdout=sys.stderr", "", 1))
            result = self.launch(original, 0)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("E28_HD partial restore", result.stdout)
            with self.assertRaises(json.JSONDecodeError):
                json.loads(result.stdout)


if __name__ == "__main__":
    if len(sys.argv) == 3:
        execute(sys.argv[1], int(sys.argv[2]))
    else:
        unittest.main()
