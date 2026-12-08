import unittest
from contextlib import contextmanager
from dataclasses import FrozenInstanceError
from unittest.mock import Mock, patch

from core import v3_e32_run_source as source

RUN = "RUN-0123456789ABCDEF"
INC = "INC-CI-INGEST-" + "0" * 32
BATCH = "1" * 64


def valid():
    return (RUN, INC, "DEMO", "CI-INGEST", "CREATED", 2,
            "v3-synthetic-ingestion", True,
            {"classification": "SYNTHETIC_INGESTION", "batch_sha256": BATCH})


class NativeRun(unittest.TestCase):
    def read(self, row, run=RUN, incident=INC):
        class Connection:
            calls = []
            def execute(self, query, params=()):
                self.calls.append((query, params))
                if len(self.calls) == 1 and query == "SET TRANSACTION READ ONLY":
                    return None
                if len(self.calls) == 2 and query.lstrip().startswith("SELECT"):
                    return Mock(fetchone=lambda: row)
                raise AssertionError("unexpected statement")

        self.conn = Connection()

        @contextmanager
        def connection():
            yield self.conn

        with patch.object(source, "_new_connection", connection):
            return source.read_canonical_run(run, incident)

    def test_exact_native_scope_and_no_write(self):
        row = valid()
        result = self.read(row)
        self.assertEqual(self.conn.calls, [
            ("SET TRANSACTION READ ONLY", ()), (source._READ, (RUN, INC)),
        ])
        self.assertIn("INNER JOIN aiops.incidents", source._READ)
        row[-1]["batch_sha256"] = "2" * 64
        self.assertEqual(result.incident_payload()["batch_sha256"], BATCH)
        self.assertEqual(result.run_fields(), {"run_id": RUN, "incident_id": INC,
            "mode": "DEMO", "scenario_id": "CI-INGEST", "status": "CREATED", "version": 2})
        with self.assertRaises(FrozenInstanceError):
            result.version = 3

    def test_invalid_key_does_not_open_database(self):
        for run, incident in (("bad", INC), (RUN, "INC-OTHER"), (RUN, None)):
            with self.subTest(run=run, incident=incident):
                with self.assertRaises(ValueError):
                    self.read(valid(), run, incident)
                self.assertEqual(self.conn.calls, [])

    def test_missing_and_foreign_row(self):
        choices = (None, (), ("RUN-FFFFFFFFFFFFFFFF", *valid()[1:]),
                   (RUN, "INC-CI-INGEST-" + "f" * 32, *valid()[2:]))
        for row in choices:
            with self.subTest(row=row), self.assertRaises(ValueError):
                self.read(row)

    def test_scope_and_version_refused(self):
        for idx, value in ((2, "LIVE"), (3, "OTHER"), (4, "RESOLVED"), (5, True),
                           (5, 0), (5, 2**31 - 3), (6, "foreign"), (7, False),
                           (8, {"classification": "SYNTHETIC_INGESTION",
                                "batch_sha256": BATCH, "tenant": "synthetic-demo"}),
                           (8, {"classification": "SYNTHETIC_INGESTION", "batch_sha256": "bad"})):
            with self.subTest(idx=idx, value=value), self.assertRaises(ValueError):
                row = list(valid())
                row[idx] = value
                self.read(tuple(row))


if __name__ == "__main__":
    unittest.main()
