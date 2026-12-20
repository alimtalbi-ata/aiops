import copy
import unittest
from demo_canonical_ingest import validate_result


def fixture():
    return {"production_authorized": False, "core": {
        "production_authorized": False, "classification": "SYNTHETIC_CANONICAL_RUN",
        "policy": "DENY", "rca": "UNKNOWN", "run": {
            "mode": "DEMO", "run_id": "RUN-0123456789ABCDEF",
            "incident_id": "INC-CI-INGEST-" + "a" * 32}},
        "stored_evidence": [{"evidence_id": "EVD-" + format(i, "016X"),
                             "payload_hash": "b" * 64} for i in range(4)]}


class CanonicalTests(unittest.TestCase):
    def test_valid_shape_not_readback(self):
        result = validate_result(fixture())
        self.assertEqual(result["evidence_count"], 4)
        self.assertTrue(result["response_shape_valid"])
        self.assertFalse(result["readback_verified"])
        self.assertFalse(result["production_authorized"])

    def test_unsafe_core(self):
        for key, value in (("policy", "ALLOW"), ("rca", "KNOWN"),
                           ("production_authorized", True), ("classification", "LIVE")):
            item = fixture()
            item["core"][key] = value
            with self.assertRaises(ValueError):
                validate_result(item)

    def test_duplicate_or_invalid_evidence(self):
        for key, value in (("evidence_id", "EVD-0000000000000000"),
                           ("payload_hash", "bad")):
            item = fixture()
            item["stored_evidence"][1][key] = value
            with self.assertRaises(ValueError):
                validate_result(item)

    def test_missing_evidence(self):
        item = fixture()
        item["stored_evidence"].pop()
        with self.assertRaises(ValueError):
            validate_result(item)

    def test_malformed_envelopes(self):
        for item in (None, [], {}, {"core": None}, {"core": {"run": []}}):
            with self.subTest(item=item), self.assertRaises(ValueError):
                validate_result(item)

    def test_malformed_fields(self):
        for key in ("run_id", "incident_id"):
            item = fixture()
            item["core"]["run"][key] = 123
            with self.subTest(key=key), self.assertRaises(ValueError):
                validate_result(item)
        for record in (None, [], {"evidence_id": 123}, {"evidence_id": "EVD-0000000000000000", "payload_hash": None}):
            item = fixture()
            item["stored_evidence"][0] = record
            with self.subTest(record=record), self.assertRaises(ValueError):
                validate_result(item)

    def test_fixed_cardinality(self):
        for count in (0, 3, 5, True, 4.0):
            with self.subTest(count=count), self.assertRaises(ValueError):
                validate_result(fixture(), count)
