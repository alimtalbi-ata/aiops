import json
import tempfile
import unittest
from pathlib import Path
from full_enterprise_campaign_execute import read_failure_summary


class FailureReportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.state = Path(self.tmp.name)
        self.report = self.state / "enterprise-worker-report.json"
        self.doc = {"source_sha": "source", "production_authorized": False,
                    "result": "INCOMPLETE", "secret": "never-export",
                    "cases": [{"incident_type": "NAS_PROTOCOL_UNAVAILABLE",
                               "phase": "VERIFY", "result": "INCOMPLETE",
                               "error_type": "ImportError", "prompt": "never-export"}]}

    def write(self):
        self.report.write_text(json.dumps(self.doc))

    def test_summary_excludes_unlisted_fields(self):
        self.write()
        result = read_failure_summary(self.state, "source")
        self.assertEqual(result["cases"][0]["error_type"], "ImportError")
        self.assertFalse(result["production_authorized"])
        self.assertNotIn("never-export", json.dumps(result))

    def test_missing(self):
        with self.assertRaises(ValueError):
            read_failure_summary(self.state, "source")

    def test_symlink(self):
        target = self.state / "other.json"
        target.write_text(json.dumps(self.doc))
        self.report.symlink_to(target)
        with self.assertRaises(ValueError):
            read_failure_summary(self.state, "source")

    def test_oversized(self):
        self.report.write_bytes(b"x" * 8388609)
        with self.assertRaises(ValueError):
            read_failure_summary(self.state, "source")

    def test_corrupt(self):
        self.report.write_text("{")
        with self.assertRaises(ValueError):
            read_failure_summary(self.state, "source")

    def test_wrong_source(self):
        self.write()
        with self.assertRaises(ValueError):
            read_failure_summary(self.state, "different")

    def test_production_authority_rejected(self):
        self.doc["production_authorized"] = True
        self.write()
        with self.assertRaises(ValueError):
            read_failure_summary(self.state, "source")


if __name__ == "__main__":
    unittest.main()
