import hashlib
import unittest

from e36_context_budget import build_context, canonical

RID = "RUN-" + "A" * 16


def evidence(number, size=1000):
    payload = {"message": "x" * size}
    raw = canonical(payload)

    return {
        "classification": "SYNTHETIC_E36_CONTEXT",
        "status": "VERIFIED",
        "run_id": RID,
        "evidence_id": f"EVD-{number:016X}",
        "payload_hash": hashlib.sha256(raw).hexdigest(),
        "total_bytes": len(raw),
        "payload": payload,
        "integrity_verified": True,
        "operational_decision": "DENY",
        "production_authorized": False
    }


class E36BudgetTests(unittest.TestCase):

    def test_complete_context(self):
        result = build_context(
            RID, [evidence(1), evidence(2)]
        )
        self.assertEqual(len(result["items"]), 2)
        self.assertEqual(result["omitted"], [])
        self.assertEqual(result["operational_decision"], "DENY")
        self.assertIs(result["production_authorized"], False)

    def test_global_budget(self):
        result = build_context(
            RID,
            [evidence(i, 10000) for i in range(1, 5)],
            byte_budget=32768
        )
        self.assertLessEqual(len(canonical(result)), 32768)
        self.assertEqual(len(result["items"]), 3)
        self.assertEqual(len(result["omitted"]), 1)
        self.assertEqual(
            result["omitted"][0]["reason"],
            "GLOBAL_CONTEXT_BUDGET"
        )

    def test_exact_budget(self):
        items = [evidence(1)]
        initial = build_context(RID, items)
        budget = len(canonical(initial))
        result = build_context(
            RID, items, byte_budget=budget
        )
        self.assertEqual(result, initial)

    def test_priority_preserved(self):
        result = build_context(
            RID,
            [evidence(1, 10000), evidence(2, 10000)],
            byte_budget=15000
        )
        self.assertEqual(
            result["items"][0]["evidence_id"],
            evidence(1)["evidence_id"]
        )
        self.assertEqual(
            result["omitted"][0]["evidence_id"],
            evidence(2)["evidence_id"]
        )

    def test_retrieval_budget(self):
        item = evidence(1)
        item.update(
            status="BUDGET_EXCEEDED",
            payload=None,
            integrity_verified=False
        )
        result = build_context(RID, [item])
        self.assertEqual(result["items"], [])
        self.assertEqual(
            result["omitted"][0]["reason"],
            "RETRIEVAL_BUDGET"
        )

    def test_duplicate_reference(self):
        with self.assertRaises(ValueError):
            build_context(RID, [evidence(1), evidence(1)])

    def test_foreign_run(self):
        item = evidence(1)
        item["run_id"] = "RUN-" + "B" * 16
        with self.assertRaises(ValueError):
            build_context(RID, [item])

    def test_corrupted_payload(self):
        item = evidence(1)
        item["payload"]["message"] = "modified"
        with self.assertRaises(ValueError):
            build_context(RID, [item])

    def test_corrupted_size(self):
        item = evidence(1)
        item["total_bytes"] += 1
        with self.assertRaises(ValueError):
            build_context(RID, [item])

    def test_unverified_payload(self):
        item = evidence(1)
        item["integrity_verified"] = False
        with self.assertRaises(ValueError):
            build_context(RID, [item])

    def test_authority_refused(self):
        for key, value in (
            ("production_authorized", True),
            ("operational_decision", "ALLOW")
        ):
            with self.subTest(key=key):
                item = evidence(1)
                item[key] = value
                with self.assertRaises(ValueError):
                    build_context(RID, [item])

    def test_metadata_budget(self):
        with self.assertRaises(ValueError):
            build_context(RID, [evidence(1)], byte_budget=10)

    def test_reference_limit(self):
        with self.assertRaises(ValueError):
            build_context(
                RID, [evidence(i) for i in range(21)]
            )

    def test_invalid_budget(self):
        for budget in (0, -1, 65537, True):
            with self.subTest(budget=budget):
                with self.assertRaises(ValueError):
                    build_context(
                        RID, [], byte_budget=budget
                    )

    def test_empty_context(self):
        result = build_context(RID, [])
        self.assertEqual(result["items"], [])
        self.assertEqual(result["omitted"], [])
        self.assertIs(result["production_authorized"], False)


if __name__ == "__main__":
    unittest.main(verbosity=2)
