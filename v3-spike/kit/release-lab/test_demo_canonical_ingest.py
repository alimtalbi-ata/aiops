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


class SequentialFixtureTests(unittest.TestCase):
    def setUp(self):
        from unittest.mock import patch
        self.selections = [{"campaign": "ENTERPRISE_DATACENTER_V3",
                            "scenario_id": str(i), "tick": 1} for i in range(8)]
        patcher = patch("demo_canonical_ingest.prepare_selections",
                        return_value={"selections": self.selections, "source_sha256": "a"*64})
        self.prepare = patcher.start()
        self.addCleanup(patcher.stop)

    def test_eight_distinct_runs(self):
        from demo_canonical_ingest import exercise_fixture
        calls = []
        def submit(selection):
            calls.append(selection)
            item = fixture()
            i = len(calls)
            item["core"]["run"]["run_id"] = "RUN-" + format(i, "016X")
            item["core"]["run"]["incident_id"] = "INC-CI-INGEST-" + format(i, "032x")
            return item
        result = exercise_fixture({}, submit)
        self.assertEqual(calls, self.selections)
        self.assertEqual(len(result["results"]), 8)
        self.assertFalse(result["enterprise_ingested"])
        self.assertFalse(result["readback_verified"])


    def test_lab_batch_bridge_eight_and_no_implicit_retry(self):
        from unittest.mock import patch, Mock
        from demo_canonical_ingest import publish_lab_batches
        batches = [[{"id":str(i)}] for i in range(8)]
        with patch("demo_canonical_ingest.prepare_batches",
                   return_value={"batches": batches, "source_sha256": "a"*64}):
            calls=[]
            def submit(batch):
                calls.append(batch)
                result=fixture()
                index=len(calls)
                result["core"]["run"]["run_id"]="RUN-"+format(index,"016X")
                result["core"]["run"]["incident_id"]="INC-CI-INGEST-"+format(index,"032x")
                return result
            report=publish_lab_batches({},submit)
            self.assertEqual(report["submitted_count"],8)
            self.assertEqual(len(calls),8)
            self.assertFalse(report["independent_readback_qualified"])
            self.assertFalse(report["gamma_browser_readback_qualified"])
            self.assertFalse(report["production_authorized"])
            duplicate=Mock(return_value=fixture())
            with self.assertRaisesRegex(ValueError,"Duplicate canonical identity"):
                publish_lab_batches({},duplicate)
            self.assertEqual(duplicate.call_count,2)
            timeout=Mock(side_effect=TimeoutError)
            with self.assertRaises(TimeoutError):
                publish_lab_batches({},timeout)
            self.assertEqual(timeout.call_count,1)
        invalid=Mock()
        with self.assertRaises(ValueError):
            publish_lab_batches({"production_authorized":True},invalid)
        invalid.assert_not_called()

    def test_duplicate_stops(self):
        from unittest.mock import Mock
        from demo_canonical_ingest import exercise_fixture
        submit = Mock(return_value=fixture())
        with self.assertRaises(ValueError):
            exercise_fixture({}, submit)
        self.assertEqual(submit.call_count, 2)

    def test_invalid_or_ambiguous_response_no_retry(self):
        from unittest.mock import Mock
        from demo_canonical_ingest import exercise_fixture
        for submit, error in ((Mock(return_value={}), ValueError),
                              (Mock(side_effect=TimeoutError), TimeoutError)):
            with self.assertRaises(error):
                exercise_fixture({}, submit)
            self.assertEqual(submit.call_count, 1)

    def test_invalid_campaign_blocks_submission(self):
        from unittest.mock import Mock
        from demo_canonical_ingest import exercise_fixture
        self.prepare.side_effect = ValueError("invalid campaign")
        submit = Mock()
        with self.assertRaises(ValueError):
            exercise_fixture({}, submit)
        submit.assert_not_called()
