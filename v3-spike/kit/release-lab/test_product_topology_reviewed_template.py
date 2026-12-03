"""Offline regression: evidence must not authorize its own Compose template."""
import unittest
from pathlib import Path
from unittest.mock import patch
from product_topology_compose import verify_reviewed_template


class ReviewedTemplateTests(unittest.TestCase):
    def setUp(self):
        self.template = Path(__file__).with_name('compose.template.yml').read_bytes()

    def test_exact_reviewed_bytes(self):
        verify_reviewed_template(self.template)

    def test_unreviewed_mutations(self):
        for old, new in (
            (b'worker.v3_boundary:app', b'worker.other:app'),
            (b'AIOPS_V3_BOUNDARY: "1"', b'AIOPS_V3_BOUNDARY: "0"'),
            (b'http://policy:813', b'http://external.invalid:813'),
            (b'pg_isready -U aiops -d aiops', b'true'),
            (b'NO_PROXY:', b'UNREVIEWED_ENV:'),
        ):
            with self.subTest(old=old):
                self.assertIn(old, self.template)
                with self.assertRaisesRegex(ValueError, 'differs from reviewed checkout'):
                    verify_reviewed_template(self.template.replace(old, new, 1))

    def test_missing_trust_anchor(self):
        with patch.object(Path, 'read_bytes', side_effect=FileNotFoundError):
            with self.assertRaises(FileNotFoundError):
                verify_reviewed_template(self.template)

    def test_noncanonical_bytes(self):
        with self.assertRaises(ValueError):
            verify_reviewed_template(self.template + b'\n# unreviewed\n')


if __name__ == '__main__':
    unittest.main()
