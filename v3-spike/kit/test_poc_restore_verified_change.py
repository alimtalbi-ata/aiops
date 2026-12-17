"""Independent restore contract: no SQL writes or runtime action."""
from copy import deepcopy
import hashlib
import json
import unittest
from poc_restore_verified_change import verify


def digest(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(",",":")).encode()).hexdigest()


def fixture():
    receipt={"receipt_id":"ACT-"+"a"*32,"completed_at":"2026-11-28T19:00:00Z"}
    payload={"classification":"V3_CORE_VERIFIED_SYNTHETIC_CHANGE","worker":{"action_receipt":receipt,"action_receipt_sha256":digest(receipt)},
             "production_authorized":False,"executed_on_host":False,"operational_decision":"DENY","causality_established":False}
    payload["record_sha256"]=digest(payload)
    cid="CHG-"+hashlib.sha256(("V3-E17:"+receipt["receipt_id"]).encode()).hexdigest()[:32]
    row={"change_id":cid,"payload":payload,"external_id":receipt["receipt_id"],"state":"COMPLETED","synthetic":True,
         "started_at":None,"completed_at":"2026-11-28T19:00:00+00:00","actor":"internal-e17-simulation","affected_nodes":["NODE-CI-ROOT"]}
    return {"change_id":cid,**deepcopy(payload)},row


class VerifiedChangeRestoreTest(unittest.TestCase):
    def test_exact_row(self):
        expected,row=fixture()
        calls=[]
        def query(sql):
            calls.append(sql)
            return json.dumps([row])
        result=verify(query,expected)
        self.assertEqual(result["result"],"PASS")
        self.assertEqual(result["row_sha256"],digest(row))
        self.assertEqual(len(calls),1)
        self.assertTrue(calls[0].startswith("SELECT "))

    def test_missing_duplicate_and_mutated_row(self):
        expected,row=fixture()
        for rows in ([],[row,row],[dict(row,state="FAILED")],[dict(row,completed_at="2026-11-28T19:01:00Z")],
                     [dict(row,payload=dict(row["payload"],production_authorized=True))]):
            with self.subTest(rows=len(rows)):
                with self.assertRaises(ValueError):
                    verify(lambda _:json.dumps(rows),expected)

    def test_invalid_identity_never_queries(self):
        expected,_=fixture()
        expected["change_id"]="foreign"
        with self.assertRaises(ValueError):
            verify(lambda _:self.fail("query must not run"),expected)

    def test_coordinated_receipt_and_row_tamper(self):
        expected,row=fixture()
        expected["worker"]["action_receipt"]["completed_at"]="2026-11-28T19:01:00Z"
        row["payload"]=deepcopy({k:v for k,v in expected.items() if k!="change_id"})
        row["completed_at"]="2026-11-28T19:01:00Z"
        with self.assertRaises(ValueError):
            verify(lambda _:json.dumps([row]),expected)
