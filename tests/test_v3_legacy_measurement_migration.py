"""Migration inventory classification tests; no database or host writes."""
import sys
from unittest.mock import patch
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"app"))
from shared.v3_legacy_measurement_migration import classify, plan, repair


class Cursor:
    def __init__(self,rows): self.rows=rows
    def fetchone(self): return self.rows[0]
    def fetchall(self): return self.rows


class ReadOnly:
    def __init__(self,read_only="on",isolation="repeatable read",obs=(),imp=()):
        self.read_only,self.isolation,self.obs,self.imp=read_only,isolation,obs,imp
        self.calls=[]
    def execute(self,sql,args=()):
        self.calls.append(sql)
        if sql=="show transaction_read_only": return Cursor([(self.read_only,)])
        if sql=="show transaction_isolation": return Cursor([(self.isolation,)])
        if sql.startswith("select observation_id"): return Cursor([(x,) for x in self.obs])
        if sql.startswith("select assessment_id from"): return Cursor([(x,) for x in self.imp])
        if sql==("select assessment_id,run_id,incident_id,service_id,impact_state,score,rationale,evidence_ids "
                 "from aiops.impact_assessments where run_id=%s order by assessment_id"):
            if self.imp:
                raise AssertionError("full impact rows must be explicitly supplied")
            return Cursor([])
        raise AssertionError("unexpected SQL")


class MigrationPlanTest(unittest.TestCase):
    def test_exact_missing_and_partial(self):
        self.assertEqual(classify(["A","B"],["B","A"]),"EXACT")
        self.assertEqual(classify([],[]),"EXACT")
        self.assertEqual(classify(["A"],[]),"MISSING")
        for a,b in [(["A","B"],["A"]),(["A"],["X"]),(["A"],["A","A"]),([],["X"])]:
            with self.assertRaises(ValueError):classify(a,b)

    def test_missing_both_inventory_is_read_only(self):
        c=ReadOnly()
        obs=[("OBS-A",None,None,None,None,None,None,"EVD-A",{})]
        imp=[("IMP-A",)]
        result=plan(c,"RUN-0123456789ABCDEF",obs,imp,"a"*64)
        self.assertEqual((result["missing_observations"],result["missing_impacts"]),(1,1))
        self.assertEqual(result["result"],"REVIEW_REQUIRED")
        self.assertFalse(result["writes_performed"])
        self.assertTrue(all(x.startswith(("show ","select ")) for x in c.calls))

    def test_writable_or_unstable_transactions_refused(self):
        for c in (ReadOnly(read_only="off"),ReadOnly(isolation="read committed")):
            with self.assertRaises(ValueError):plan(c,"RUN-0123456789ABCDEF",[],[],"a"*64)
            self.assertTrue(all(x.startswith("show ") for x in c.calls))

    def test_impact_without_observations_refused(self):
        c=ReadOnly(imp=["IMP-A"])
        with self.assertRaises(ValueError):
            plan(c,"RUN-0123456789ABCDEF",[("OBS-A",None,None,None,None,None,None,"EVD-A",{})],[("IMP-A",)],"a"*64)


    def test_plan_digest_binds_gate_and_identity(self):
        c=ReadOnly()
        obs=[("OBS-A",None,None,None,None,None,None,"EVD-A",{})]
        p=plan(c,"RUN-0123456789ABCDEF",obs,[],"a"*64)
        self.assertEqual(p,plan(c,"RUN-0123456789ABCDEF",obs,[],"a"*64))
        self.assertNotEqual(p["plan_sha256"],plan(c,"RUN-0123456789ABCDEF",obs,[],"b"*64)["plan_sha256"])

    def test_stale_plan_refuses_before_writes(self):
        c=ReadOnly(read_only="off",isolation="serializable")
        obs=[("OBS-A",None,None,None,None,None,None,"EVD-A",{})]
        with patch("shared.v3_legacy_measurement_migration.verify_observations") as writer:
            with self.assertRaisesRegex(ValueError,"stale"):
                repair(c,"RUN-0123456789ABCDEF",obs,[],"a"*64,"0"*64)
            writer.assert_not_called()

    def test_explicit_repair_refuses_read_only(self):
        with self.assertRaises(ValueError):
            repair(ReadOnly(),"RUN-0123456789ABCDEF",[],[],"a"*64,"b"*64)


    def test_exact_empty_impact_readback_is_not_skipped(self):
        c=ReadOnly()
        p=plan(c,"RUN-0123456789ABCDEF",[],[],"a"*64)
        self.assertEqual(p["result"],"NO_REPAIR_NEEDED")
        self.assertTrue(any(x.startswith("select assessment_id,run_id,incident_id") for x in c.calls))
        self.assertTrue(all(x.startswith(("show ","select ")) for x in c.calls))

    def test_plan_digest_binds_run_and_projection_identities(self):
        rid = "RUN-0123456789ABCDEF"
        a = ("OBS-A",None,None,None,None,None,None,"EVD-A",{})
        b = ("OBS-B",None,None,None,None,None,None,"EVD-B",{})
        original = plan(ReadOnly(),rid,[a,b],[("IMP-A",),("IMP-B",)],"a"*64)
        reordered = plan(ReadOnly(),rid,[b,a],[("IMP-B",),("IMP-A",)],"a"*64)
        self.assertEqual(original,reordered)
        for different in (
            plan(ReadOnly(),"RUN-FEDCBA9876543210",[a,b],[("IMP-A",),("IMP-B",)],"a"*64),
            plan(ReadOnly(),rid,[a,("OBS-C",*b[1:])],[("IMP-A",),("IMP-B",)],"a"*64),
            plan(ReadOnly(),rid,[a,b],[("IMP-A",),("IMP-C",)],"a"*64),
        ):
            self.assertNotEqual(original["plan_sha256"],different["plan_sha256"])

    def test_invalid_identity_refused_before_inventory(self):
        for rid, digest in (
            ("RUN-INVALID","a"*64),
            ("RUN-0123456789ABCDEF","A"*64),
            ("RUN-0123456789ABCDEF","a"*63),
        ):
            with self.subTest(rid=rid,digest=digest):
                c=ReadOnly()
                with self.assertRaisesRegex(ValueError,"invalid verified gate identity"):
                    plan(c,rid,[],[],digest)
                self.assertEqual(c.calls,["show transaction_read_only","show transaction_isolation"])

    def test_invalid_review_sha_refused_before_inventory(self):
        for digest in (None,"a"*63,"A"*64):
            with self.subTest(digest=digest):
                c=ReadOnly(read_only="off",isolation="serializable")
                with self.assertRaisesRegex(ValueError,"reviewed plan SHA required"):
                    repair(c,"RUN-0123456789ABCDEF",[],[],"a"*64,digest)
                self.assertEqual(c.calls,["show transaction_read_only","show transaction_isolation"])
