"""Migration inventory classification tests; no database or host writes."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"app"))
from shared.v3_legacy_measurement_migration import classify, plan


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
