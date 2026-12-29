"""Restored ledger integrity: routed-role binding and E36 GAMMA projection."""
import hashlib
import json
import tempfile
import unittest
from contextlib import closing
from copy import deepcopy
from unittest.mock import patch
from urllib.error import URLError
from urllib.request import OpenerDirector, Request

from ai_invocation_ledger import InvocationLedger, validate_rag_receipt
from dgx_fallback_router import DGXFallbackRouter, lab_pair
from enterprise_context import digest
from gamma_ai_telemetry import decision_snapshot, snapshot
from rag_model_advisory import DGX_ENDPOINT, DGX_MODEL
import test_e36_ledger as fixture
import test_rag_model_advisory as rag_fixture


def db_hash(ledger):
    return hashlib.sha256(ledger.clock.path.read_bytes()).hexdigest()


class E36GammaReadbackTests(unittest.TestCase):
    def setUp(self):
        self.fixture = fixture.E36LedgerTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.source = self.fixture.ledger

    def restored(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        copy = InvocationLedger(root.name)
        with closing(self.source.clock.connect()) as src, closing(copy.clock.connect()) as dst:
            src.backup(dst)
        return copy

    def routed(self, profile):
        a, c = lab_pair(profile)
        primary = {"endpoint": DGX_ENDPOINT, "model": DGX_MODEL}
        real_open = OpenerDirector.open
        attempts = []
        with rag_fixture.provider(a["model"], "ANALYST") as (local_a, seen_a), \
             rag_fixture.provider(c["model"], "CRITIC") as (local_c, seen_c):
            def isolated_open(opener, req, *args, **kwargs):
                payload = json.loads(req.data)
                context = json.loads(payload["messages"][1]["content"])
                role = "CRITIC" if "analyst_selection" in context else "ANALYST"
                attempts.append((role, req.full_url, payload["model"]))
                if req.full_url == DGX_ENDPOINT:
                    raise URLError("synthetic transport unavailable")
                expected, target = (a, local_a) if role == "ANALYST" else (c, local_c)
                self.assertEqual(req.full_url, expected["endpoint"])
                self.assertEqual(payload["model"], expected["model"])
                return real_open(opener, Request(target["endpoint"], data=req.data,
                    headers=dict(req.header_items()), method="POST"), *args, **kwargs)

            with patch.object(OpenerDirector, "open", isolated_open), \
                 patch.object(self.source.clock, "historical_documents", side_effect=self.fixture.docs):
                result = self.source.execute_rag(self.fixture.history, primary, primary,
                    router=DGXFallbackRouter(a, c), e36_retrieved=self.fixture.items)
            self.assertEqual((len(seen_a), len(seen_c)), (1, 1))
        self.assertEqual(attempts, [
            ("ANALYST", DGX_ENDPOINT, DGX_MODEL), ("ANALYST", a["endpoint"], a["model"]),
            ("CRITIC", DGX_ENDPOINT, DGX_MODEL), ("CRITIC", c["endpoint"], c["model"])])
        self.assertFalse(result["assessment"]["model_independence_attested"])
        ident = result["review_id"]
        record = self.source.read(ident)["record"]
        self.assertEqual([x["model"] for x in record["invocations"]], [a["model"], c["model"]])
        self.assertEqual([x["status"] for x in record["invocations"]], ["VALIDATED", "VALIDATED"])
        self.assertTrue(all(x["dgx_attempt"]["status"] == "UNAVAILABLE_OR_INVALID"
                            for x in record["invocations"]))
        return ident, record

    def assert_clean(self, copy, ident, record):
        before = db_hash(copy)
        self.assertEqual(copy.read(ident), self.source.read(ident))
        self.assertEqual(snapshot(copy.clock, record["run_ids"])["operational_decision"], "DENY")
        view = decision_snapshot(copy.clock, ident, record["run_ids"])
        self.assertEqual(view["decision"], self.source.read_decision(ident)["decision"])
        self.assertFalse(view["action_authorized"])
        self.assertFalse(view["inference_performed"])
        self.assertEqual(db_hash(copy), before)

    def test_routed_roles_and_shared_model(self):
        ident, record = self.routed("legacy")
        original = db_hash(self.source)
        self.assert_clean(self.restored(), ident, record)
        for index, foreign in ((0, record["invocations"][1]["model"]),
                               (1, record["invocations"][0]["model"])):
            with self.subTest(role=record["invocations"][index]["role"]):
                copy = self.restored()
                changed = deepcopy(record)
                changed["invocations"][index]["model"] = foreign
                with closing(copy.clock.connect()) as db, db:
                    db.execute("UPDATE ai_invocation_reviews SET payload=?,payload_hash=? WHERE review_id=?",
                               (json.dumps(changed), digest(changed), ident))
                before = db_hash(copy)
                for name, read in (
                    ("ledger", lambda: copy.read(ident)),
                    ("gamma", lambda: snapshot(copy.clock, record["run_ids"])),
                ):
                    with self.subTest(reader=name), self.assertRaises(ValueError):
                        read()
                self.assertEqual(db_hash(copy), before)
        self.assertEqual(db_hash(self.source), original)
        ident, record = self.routed("qwen35-9b-shared")
        self.assert_clean(self.restored(), ident, record)
        for version in ("E25_V5", "E36_V1", "E36_V2"):
            for receipt in record["invocations"]:
                with self.subTest(version=version, role=receipt["role"]):
                    r = deepcopy(receipt)
                    r["prompt_version"] = r["dgx_attempt"]["prompt_version"] = version
                    self.assertEqual(validate_rag_receipt(r), r)
                    r["dgx_attempt"]["status"] = "REJECTED"
                    with self.assertRaises(ValueError):
                        validate_rag_receipt(r)

    def test_e36_projection_rehashed_after_restore(self):
        result = self.fixture.execute()
        ident = result["review_id"]
        record = self.source.read(ident)["record"]
        decision = self.source.read_decision(ident)["decision"]
        original = db_hash(self.source)
        self.assert_clean(self.restored(), ident, record)
        for alteration in ("status", "missing"):
            with self.subTest(alteration=alteration):
                copy = self.restored()
                changed = deepcopy(decision)
                if alteration == "status":
                    row = changed["e36_evidence"]["candidates"][0]["availability"][0]
                    self.assertEqual(row["status"], "VERIFIED")
                    row["status"] = "NOT_RETRIEVED"
                else:
                    del changed["e36_evidence"]
                with closing(copy.clock.connect()) as db, db:
                    db.execute("UPDATE ai_decision_handoffs SET payload=?,payload_hash=? WHERE review_id=?",
                               (json.dumps(changed), digest(changed), ident))
                before = db_hash(copy)
                with self.assertRaises(ValueError):
                    copy.read_decision(ident)
                with self.assertRaises(ValueError):
                    decision_snapshot(copy.clock, ident, record["run_ids"])
                self.assertEqual(db_hash(copy), before)
        self.assertEqual(db_hash(self.source), original)
        legacy = self.fixture.execute(enabled=False)["review_id"]
        self.assert_clean(self.restored(), legacy, self.source.read(legacy)["record"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
