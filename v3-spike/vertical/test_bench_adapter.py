import unittest

from bench_adapter import SCHEMA_VERSION, digest, evaluate, validate_prediction, validate_task


def task(case="case-1", candidates=None):
    return {
        "schema_version": SCHEMA_VERSION,
        "benchmark": "rcaeval",
        "case_id": case,
        "candidate_ids": candidates or ["svc-a", "svc-b", "svc-c"],
        "modalities": ["metrics", "logs"],
        "provenance": {"source_commit": "fixture-only", "license_status": "synthetic"},
        "task_view_ref": "fixture://blind/" + case,
    }


def prediction(case, ranks, abstained=False, reason="NONE"):
    return {
        "schema_version": SCHEMA_VERSION,
        "benchmark": "rcaeval",
        "case_id": case,
        "ranks": ranks,
        "abstained": abstained,
        "reason_code": reason,
        "provenance": {"adapter": "fixture-v1"},
    }


class BenchAdapterTests(unittest.TestCase):
    def test_digest_is_deterministic_and_key_order_independent(self):
        self.assertEqual(digest({"b": 2, "a": 1}), digest({"a": 1, "b": 2}))

    def test_rejects_oracle_keys_recursively_and_answer_paths(self):
        for bad in (
            task() | {"metadata": {"ground_truth": "svc-a"}},
            task() | {"metadata": {"Ground Truth": "svc-a"}},
            task() | {"metadata": {"root cause": "svc-a"}},
            task() | {"metadata": {"expected root cause": "svc-a"}},
            task() | {"metadata": {"answer text": "svc-a"}},
            task() | {"metadata": {"target": "svc-a"}},
            task() | {"task_view_ref": "dataset/answers/case-1.json"},
            task() | {"task_view_ref": "OpenRCA/record.csv"},
            task() | {"task_view_ref": "fixture/%2567round_truth/case.json"},
            task() | {"provenance": {"source_commit": "fixture-only", "license_status": "synthetic",
                                     "dataset_path": "fixture/blind/answers/case.json"}},
            task() | {"provenance": {"source_commit": "fixture-only", "license_status": "synthetic",
                                     "source_uri": "OpenRCA/record.csv"}},
            task() | {"candidate_ids": ["svc-a", "svc-a"]},
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                validate_task(bad)

    def test_provenance_and_nested_metadata_are_bounded(self):
        for bad in (
            task() | {"provenance": {}},
            task() | {"provenance": {"source_commit": "fixture-only"}},
            task() | {"provenance": {"source_commit": "fixture-only", "license_status": "synthetic",
                                     "dataset_path": "fixture/%2561nswers/case.json"}},
            task() | {"provenance": {"source_commit": "x" * 9000, "license_status": "synthetic"}},
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                validate_task(bad)
        nested = "value"
        for _ in range(18):
            nested = {"nested": nested}
        with self.assertRaises(ValueError):
            validate_task(task() | {"metadata": nested})
        allowed = task() | {"provenance": {"source_commit": "fixture-only",
                                             "license_status": "synthetic",
                                             "source_uri": "fixture://blind/case-1"}}
        self.assertEqual(validate_task(allowed), allowed)

    def test_rejects_invalid_and_non_increasing_utc_windows(self):
        for window in (
            {"start": "not-a-dateZ", "end": "2026-01-01T00:00:00Z"},
            {"start": "2026-01-01T00:00:00+00:00", "end": "2026-01-02T00:00:00Z"},
            {"start": "2026-01-02T00:00:00Z", "end": "2026-01-01T00:00:00Z"},
        ):
            with self.subTest(window=window), self.assertRaises(ValueError):
                validate_task(task() | {"time_window": window})

    def test_rejects_prediction_identity_candidate_and_rank_errors(self):
        t = task()
        for bad in (
            prediction("other", ["svc-a"]),
            prediction("case-1", ["svc-x"]),
            prediction("case-1", ["svc-a", "svc-a"]),
            prediction("case-1", ["svc-a"], True, "INSUFFICIENT_EVIDENCE"),
            prediction("case-1", [], False),
            prediction("case-1", [], True, "NONE"),
            prediction("case-1", ["svc-a"], False, "INSUFFICIENT_EVIDENCE"),
            prediction("case-1", ["svc-a"]) | {"reason_code": []},
            prediction("case-1", ["svc-a"]) | {"provenance": {"adapter": "fixture-v1",
                                                               "artifact_url": "fixture/labels/case.json"}},
            prediction("case-1", ["svc-a"]) | {"provenance": {}},
            prediction("case-1", ["svc-a"]) | {"model": "not-an-object"},
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                validate_prediction(bad, t)

    def test_metrics_and_denominators_include_missing_and_abstention(self):
        tasks = [task("a"), task("b"), task("c"), task("d")]
        preds = [
            prediction("a", ["svc-b", "svc-a"]),
            prediction("b", [], True, "INSUFFICIENT_EVIDENCE"),
            prediction("c", ["svc-c"]),
        ]
        report = evaluate(tasks, preds, {"a": "svc-a", "b": "svc-a", "c": "svc-c", "d": "svc-a"})
        self.assertEqual(report["eligible_cases"], 4)
        self.assertEqual(report["missing_predictions"], 1)
        self.assertEqual(report["abstained_cases"], 1)
        self.assertEqual(report["metrics"]["hit_at_1"], 0.25)
        self.assertEqual(report["metrics"]["hit_at_3"], 0.5)
        self.assertEqual(report["metrics"]["mrr"], 0.375)
        self.assertFalse(report["production_authorized"])
        self.assertFalse(report["causality_established"])

    def test_malformed_and_duplicate_predictions_are_counted_not_silently_dropped(self):
        tasks = [task("a"), task("b")]
        preds = [prediction("a", ["svc-a"]), prediction("a", ["svc-b"]), {"case_id": "b"}]
        report = evaluate(tasks, preds, {"a": "svc-a", "b": "svc-b"})
        self.assertEqual(report["predicted_cases"], 1)
        self.assertEqual(report["malformed_or_duplicate_predictions"], 2)
        self.assertEqual(report["missing_predictions"], 1)

    def test_rejects_duplicate_task_ids_invalid_truth_and_bad_k(self):
        with self.assertRaises(ValueError):
            evaluate([task("a"), task("a")], [], {"a": "svc-a"})
        with self.assertRaises(ValueError):
            evaluate([task("a")], [], {"a": "svc-x"})
        with self.assertRaises(ValueError):
            evaluate([task(candidates=["svc-a"]) | {"case_id": []}], [], {})
        for bad_ks in ((0,), (1, 1), None):
            with self.subTest(ks=bad_ks), self.assertRaises(ValueError):
                evaluate([task("a")], [], {"a": "svc-a"}, ks=bad_ks)


if __name__ == "__main__":
    unittest.main()
