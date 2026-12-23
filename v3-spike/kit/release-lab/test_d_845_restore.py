import json
import unittest
from unittest.mock import Mock
from d_845_restore import restore, verify_dossier
from e17_pg_restore import ENTERPRISE_TABLES, TABLES, sha, snapshot


class RestoreContract(unittest.TestCase):
    def test_digest_before_restore(self):
        query, apply = Mock(), Mock()
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            restore(b"tamper", sha(b"original"), query, apply)
        query.assert_not_called()
        apply.assert_not_called()

    def test_empty_only(self):
        apply = Mock()
        for state in (b"1", b"", b"error"):
            with self.assertRaisesRegex(ValueError, "not empty"):
                restore(b"x", sha(b"x"), lambda _:state, apply)
        apply.assert_not_called()
        restore(b"x",sha(b"x"),lambda _:b"0",apply)
        apply.assert_called_once_with(b"x")

    def test_table_profiles_stay_separate(self):
        def query(tables):
            def read(sql):
                if "FROM pg_tables" in sql:
                    return "\n".join(sorted(tables)).encode()
                if "count(*)" in sql:
                    return b"0"
                return b"{}" if "jsonb_build_object" in sql else b""
            return read
        self.assertEqual(len(snapshot(query(TABLES))["tables"]), 17)
        self.assertEqual(len(snapshot(query(ENTERPRISE_TABLES),named_enterprise=True)["tables"]), 20)
        for tables,profile in ((TABLES,True),(ENTERPRISE_TABLES,False),(ENTERPRISE_TABLES|{"extra"},True)):
            with self.assertRaisesRegex(ValueError,"unexpected LAB"):
                snapshot(query(tables), named_enterprise=profile)

    def test_dossier_identity(self):
        report = {"run_id":"RUN-"+"0"*16,"incident_id":"INC-CI-INGEST-"+"a"*32,
                  "evidence":{str(i):str(i)*64 for i in range(4)}}
        def verify(iid, evidence):
            verify_dossier(Mock(side_effect=[json.dumps([[iid,"DEMO","CI-INGEST"]]),
                                              json.dumps(evidence)]),report)
        rows = list(report["evidence"].items())
        verify(report["incident_id"], rows)
        with self.assertRaisesRegex(ValueError, "Run binding"):
            verify("foreign",rows)
        for change in (rows[:-1], rows[:-1]+rows[:1], rows+[rows[0]]):
            with self.assertRaisesRegex(ValueError, "Evidence binding"):
                verify(report["incident_id"], change)
