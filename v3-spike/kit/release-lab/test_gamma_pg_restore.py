import json
import unittest
from unittest.mock import patch
from gamma_pg_restore import admit, compare, inventory, sha


class GammaRestoreTest(unittest.TestCase):
    def setUp(self):
        self.rid = "RUN-" + "A"*16
        self.refs = {f"EVD-{i}": "b"*64 for i in range(4)}

    def query(self, sql):
        return b"1" if "count(*)" in sql else json.dumps(self.refs).encode()

    def test_hash_and_empty_target(self):
        admit(b"dump", sha(b"dump"), lambda _: b"0")
        with self.assertRaisesRegex(ValueError, "backup digest"):
            admit(b"changed", sha(b"dump"), lambda _: self.fail("unexpected SQL"))
        with self.assertRaisesRegex(ValueError, "destination occupied"):
            admit(b"dump", sha(b"dump"), lambda _: b"1")

    def test_source_and_copy(self):
        compare({"rows": 1}, {"rows": 1}, {"rows": 1})
        with self.assertRaisesRegex(ValueError, "source changed"):
            compare(1, 1, 2)
        with self.assertRaisesRegex(ValueError, "restore mismatch"):
            compare(1, 2, 1)

    def test_mixed_evidence(self):
        with self.assertRaisesRegex(ValueError, "evidence mismatch"):
            inventory(self.query, self.rid, ["other", *list(self.refs)[1:]])

    def test_invalid_identity(self):
        with self.assertRaisesRegex(ValueError, "journey identity"):
            inventory(self.query, "foreign", list(self.refs))
        with self.assertRaisesRegex(ValueError, "missing GAMMA Run"):
            inventory(lambda _: b"0", self.rid, list(self.refs))

    def test_metadata(self):
        def probe(query):
            sql = "SELECT column_name,ordinal_position,data_type FROM information_schema.columns"
            self.assertIn("row_number() over (partition by table_name order by ordinal_position)", query(sql))
            return {}
        with patch("gamma_pg_restore.snapshot", probe):
            row = inventory(lambda sql: sql if "information_schema" in sql else self.query(sql),
                            self.rid, list(self.refs))
            self.assertEqual(row["evidence_sha256"], sha(json.dumps(self.refs, sort_keys=True).encode()))
