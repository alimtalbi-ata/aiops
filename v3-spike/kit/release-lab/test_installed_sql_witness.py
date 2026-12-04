"""Contract checks with a stubbed psql runner; no runtime qualification."""
import copy
import json
import unittest
from unittest.mock import Mock
from installed_sql_witness import witness

RID = "RUN-" + "A" * 16
IID = "INC-CI-INGEST-" + "a" * 32
E1, E2 = "EVD-" + "B" * 16, "EVD-" + "C" * 16


class SQLWitnessTest(unittest.TestCase):
    def setUp(self):
        self.gamma = dict(run_id=RID, incident_id=IID, evidence={E1: "a"*64, E2: "b"*64})
        self.pg = dict(self.gamma, transaction_read_only=True, mode="DEMO", execution_receipt_count=0)
        self.runner = Mock(return_value=json.dumps(self.pg))

    def test_exact_witness_has_bounded_read_only_query(self):
        result = witness(self.runner, ["compose"], {}, self.gamma)
        self.assertEqual(result["evidence"], self.gamma["evidence"])
        args = self.runner.call_args
        q = args.kwargs["stdin"].decode()
        self.assertIn("BEGIN READ ONLY;", q)
        self.assertIn("ROLLBACK;", q)
        self.assertIn("x.run_id = r.run_id", q)
        self.assertIn(RID, q)
        self.assertIn(E1, q)
        self.assertIn("e.payload_hash", q)
        self.assertNotIn("e.payload ", q)
        self.assertEqual(args.kwargs["timeout"], 15)

    def test_rejects_bad_receipt_or_unverified_columns(self):
        for key, value in [("transaction_read_only", False), ("mode", "PROD"),
                           ("run_id", "RUN-"+"0"*16), ("incident_id", "other"),
                           ("execution_receipt_count", 1), ("execution_receipt_count", False),
                           ("evidence", {}), ("evidence", {E1:"a"*64,E2:"c"*64}),
                           ("additional_column", "unverified")]:
            with self.subTest(key=key, value=value):
                self.runner.return_value = json.dumps(dict(self.pg, **{key: value}))
                with self.assertRaises(ValueError):
                    witness(self.runner, [], {}, self.gamma)

    def test_invalid_identity_never_invokes_psql(self):
        for rid in ["x'; --", "RUN-"+"a"*16, None]:
            with self.subTest(rid=rid):
                with self.assertRaises(ValueError):
                    witness(self.runner, [], {}, dict(self.gamma, run_id=rid))
        bad = copy.deepcopy(self.gamma)
        bad["evidence"] = {"x'; --":"a"*64, E2:"b"*64}
        with self.assertRaises(ValueError):
            witness(self.runner, [], {}, bad)
        self.runner.assert_not_called()
