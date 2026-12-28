import hashlib
import unittest

from copy import deepcopy
from unittest.mock import patch

from enterprise_context import digest
from e36_context_budget import canonical
from e36_historical_binding import bind_historical_evidence

RUN_A = "RUN-" + "A" * 16
RUN_B = "RUN-" + "B" * 16


def evidence(run, number, size=1000):
    payload = {"message": "x" * size}
    raw = canonical(payload)

    return {
        "classification": "SYNTHETIC_E36_CONTEXT",
        "status": "VERIFIED",
        "run_id": run,
        "evidence_id": f"EVD-{number:016X}",
        "payload_hash": hashlib.sha256(raw).hexdigest(),
        "total_bytes": len(raw),
        "payload": payload,
        "integrity_verified": True,
        "operational_decision": "DENY",
        "production_authorized": False
    }


def reference(item):
    return {
        k: item[k]
        for k in ("run_id", "evidence_id", "payload_hash")
    }


class E36BindingTests(unittest.TestCase):

    def setUp(self):
        self.a = evidence(RUN_A, 1)
        self.b = evidence(RUN_B, 2)

        self.baseline = {
            "correlation_sha256": "a" * 64,
            "candidates_truncated": False,
            "hypotheses": [{
                "hypothesis_id": "HC-TEST",
                "dependency_evidence": [reference(self.a)],
                "dependent_evidence": [reference(self.b)]
            }]
        }

        mock = patch(
            "e36_historical_binding.assess",
            return_value={"analyst": self.baseline}
        )
        self.assess = mock.start()
        self.addCleanup(mock.stop)

    def bind(self, items=None, **kwargs):
        return bind_historical_evidence(
            {},
            [self.a, self.b] if items is None else items,
            **kwargs
        )

    def test_multirun_binding(self):
        result = self.bind()
        self.assertEqual(len(result["runs"]), 2)
        self.assertEqual(len(result["candidates"]), 1)
        self.assertEqual(result["missing"], [])
        self.assertEqual(result["root_cause"], "UNKNOWN")
        self.assertEqual(result["operational_decision"], "DENY")
        self.assertIs(result["production_authorized"], False)
        self.assertIs(result["causality_established"], False)

    def test_binding_digest(self):
        result = self.bind()
        sha = result.pop("binding_sha256")
        self.assertEqual(sha, digest(result))

    def test_deterministic_binding(self):
        self.assertEqual(self.bind(), self.bind())

    def test_missing_evidence(self):
        result = self.bind([self.a])
        self.assertEqual(
            result["missing"], [reference(self.b)]
        )

    def test_no_retrieved_evidence(self):
        result = self.bind([])
        self.assertEqual(len(result["missing"]), 2)
        self.assertEqual(result["runs"], [])

    def test_foreign_run(self):
        item = deepcopy(self.a)
        item["run_id"] = "RUN-" + "C" * 16
        with self.assertRaises(ValueError):
            self.bind([item])

    def test_run_substitution(self):
        item = deepcopy(self.a)
        item["run_id"] = RUN_B
        with self.assertRaises(ValueError):
            self.bind([item])

    def test_unknown_evidence(self):
        with self.assertRaises(ValueError):
            self.bind([evidence(RUN_A, 99)])

    def test_hash_substitution(self):
        item = deepcopy(self.a)
        item["payload_hash"] = "0" * 64
        with self.assertRaises(ValueError):
            self.bind([item])

    def test_payload_substitution(self):
        item = deepcopy(self.a)
        item["payload"]["message"] = "modified"
        with self.assertRaises(ValueError):
            self.bind([item])

    def test_duplicate_evidence(self):
        with self.assertRaises(ValueError):
            self.bind([self.a, self.a])

    def test_partial_history(self):
        self.baseline["candidates_truncated"] = True
        with self.assertRaises(ValueError):
            self.bind()

    def test_conflicting_historical_hash(self):
        ref = reference(self.a)
        ref["payload_hash"] = "0" * 64

        self.baseline["hypotheses"][0][
            "dependent_evidence"
        ].append(ref)

        with self.assertRaises(ValueError):
            self.bind()

    def test_global_multirun_budget(self):
        result = self.bind(byte_budget=2000)

        self.assertLessEqual(
            len(canonical(result)), 2000
        )

        omitted = [
            item
            for run in result["runs"]
            for item in run["omitted"]
        ]

        self.assertGreater(len(omitted), 0)

        self.assertTrue(all(
            item["reason"] == "GLOBAL_HISTORICAL_BUDGET"
            for item in omitted
        ))

    def test_metadata_budget(self):
        with self.assertRaises(ValueError):
            self.bind(byte_budget=10)

    def test_authority_refused(self):
        for key, value in (
            ("production_authorized", True),
            ("operational_decision", "ALLOW")
        ):
            with self.subTest(key=key):
                item = deepcopy(self.a)
                item[key] = value
                with self.assertRaises(ValueError):
                    self.bind([item])

    def test_input_not_modified(self):
        items = [self.a, self.b]
        original = deepcopy(items)
        result = self.bind(items)

        self.assertEqual(items, original)

        result["runs"][0]["items"][0][
            "payload"
        ]["message"] = "modified"

        self.assertEqual(items, original)

    def test_reference_limit(self):
        with self.assertRaises(ValueError):
            self.bind([self.a] * 21)


if __name__ == "__main__":
    unittest.main(verbosity=2)
