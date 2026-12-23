import unittest
from unittest.mock import patch
import named_e17_pg_readback as pg

class RestoreReadbackTests(unittest.TestCase):
    def setUp(self):
        self.native={"runs":[{"run_id":"RUN-A"}]}
        self.snapshot={"stage":"PASS","learn":"PENDING","commands":2}
        self.core={"classification":"V3_E17_CORE_NATIVE_RECONCILIATION_READBACK",
                   "run_id":"RUN-A","production_authorized":False,
                   "native":self.snapshot,"native_sha256":pg.digest(self.snapshot)}

    def check(self, restored=None, reconciliation=None, binary=False):
        with patch.object(pg,"pins",return_value={"run_id":"RUN-A","comparison_run_id":"RUN-B"}), \
             patch.object(pg,"sql_query",return_value="SELECT 1"), \
             patch.object(pg,"validate_sql",return_value=self.native if restored is None else restored), \
             patch.object(pg,"reconciliation_snapshot",side_effect=lambda read, rid: self.read_snapshot(read, reconciliation)):
            return pg.verify(lambda _: b"{}\n" if binary else "{}",{}, {},self.native,self.core)

    def read_snapshot(self, read, reconciliation):
        self.assertEqual(read("SELECT 1"), "{}")
        return self.snapshot if reconciliation is None else reconciliation

    def test_identical(self):
        self.assertEqual(self.check()["native_sha256"],pg.digest(self.native))

    def test_changed_evidence(self):
        with self.assertRaisesRegex(ValueError,"native evidence differs"):
            self.check(restored={})

    def test_changed_reconciliation(self):
        with self.assertRaisesRegex(ValueError,"reconciliation differs"):
            self.check(reconciliation={})

    def test_wrong_source_digest(self):
        self.core["native_sha256"]="0"*64
        with self.assertRaisesRegex(ValueError,"invalid source"):
            self.check()

    def test_production_denied(self):
        self.core["production_authorized"]=True
        with self.assertRaisesRegex(ValueError,"invalid source"):
            self.check()

    def test_binary_sql_adapter(self):
        self.assertEqual(self.check(binary=True),self.check())
