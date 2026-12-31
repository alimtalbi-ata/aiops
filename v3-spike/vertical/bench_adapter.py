"""Offline synthetic-fixture benchmark adapter; never operational evidence."""
from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from datetime import datetime, timezone
from urllib.parse import unquote

SCHEMA_VERSION = "AIOPS_BENCH_V1"
BENCHMARKS = {"openrca", "rcaeval"}
FORBIDDEN_KEYS = {
    "answer", "answers", "label", "labels", "ground_truth", "groundtruth",
    "root_cause", "fault_type", "expected", "target",
}
ORACLE_KEY_TOKENS = {"answer", "answers", "label", "labels", "ground", "truth", "root", "cause", "expected", "target"}
MAX_TASKS = 10000
MAX_CANDIDATES = 500
MAX_RANKS = 100


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def digest(value):
    return hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()


def _normalized_key(key):
    return re.sub(r"[^a-z0-9]+", "_", str(key).strip().lower()).strip("_")


def _reject_oracle(value, path="$"):
    if isinstance(value, dict):
        for key, child in value.items():
            normalized = _normalized_key(key)
            tokens = set(normalized.split("_"))
            if normalized in FORBIDDEN_KEYS or normalized.endswith("_ground_truth") or tokens.intersection(ORACLE_KEY_TOKENS):
                raise ValueError("answer-bearing field is forbidden")
            _reject_oracle(child, path + "." + str(key))
    elif isinstance(value, (list, tuple)):
        for index, child in enumerate(value):
            _reject_oracle(child, path + "[" + str(index) + "]")


def _utc_timestamp(value):
    if not isinstance(value, str) or not value.endswith("Z"):
        raise ValueError("time window must use explicit UTC Z timestamps")
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError as exc:
        raise ValueError("invalid UTC timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() != timezone.utc.utcoffset(parsed):
        raise ValueError("time window must use UTC timestamps")
    return parsed


def validate_task(task):
    if not isinstance(task, dict):
        raise ValueError("task must be an object")
    _reject_oracle(task)
    required = {"schema_version", "benchmark", "case_id", "candidate_ids", "modalities", "provenance"}
    if not required.issubset(task) or set(task) - (required | {"task_view_ref", "time_window"}):
        raise ValueError("unexpected task schema")
    if task["schema_version"] != SCHEMA_VERSION or not isinstance(task["benchmark"], str) or task["benchmark"] not in BENCHMARKS:
        raise ValueError("unsupported schema or benchmark")
    if not isinstance(task["case_id"], str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,128}", task["case_id"]):
        raise ValueError("invalid case_id")
    candidates = task["candidate_ids"]
    if not isinstance(candidates, list) or not 1 <= len(candidates) <= MAX_CANDIDATES:
        raise ValueError("invalid candidate list")
    if any(not isinstance(x, str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,128}", x) for x in candidates):
        raise ValueError("invalid candidate id")
    if len(set(candidates)) != len(candidates):
        raise ValueError("duplicate candidate id")
    modalities = task["modalities"]
    if not isinstance(modalities, list) or not modalities or any(
        not isinstance(x, str) or x not in {"metrics", "logs", "traces", "events"} for x in modalities
    ) or len(set(modalities)) != len(modalities):
        raise ValueError("invalid modalities")
    if not isinstance(task["provenance"], dict):
        raise ValueError("provenance is required")
    if "task_view_ref" in task:
        ref = task["task_view_ref"]
        if not isinstance(ref, str) or not ref or len(ref) > 2048:
            raise ValueError("invalid task_view_ref")
        decoded = ref
        for _ in range(2):
            decoded = unquote(decoded)
        normalized_ref = re.sub(r"[^a-z0-9]+", "_", decoded.lower().replace("\\", "/"))
        if any(token in normalized_ref for token in ("ground_truth", "groundtruth", "answer", "label", "record_csv")):
            raise ValueError("answer-bearing task reference is forbidden")
    window = task.get("time_window")
    if window is not None:
        if not isinstance(window, dict) or set(window) != {"start", "end"}:
            raise ValueError("invalid time window")
        start, end = (_utc_timestamp(window[k]) for k in ("start", "end"))
        if start >= end:
            raise ValueError("time window must be increasing")
    return task


def validate_prediction(prediction, task):
    validate_task(task)
    if not isinstance(prediction, dict):
        raise ValueError("prediction must be an object")
    _reject_oracle(prediction)
    required = {"schema_version", "benchmark", "case_id", "ranks", "abstained", "reason_code", "provenance"}
    if set(prediction) - (required | {"evidence_refs", "model", "usage"}) or not required.issubset(prediction):
        raise ValueError("unexpected prediction schema")
    for field in ("schema_version", "benchmark", "case_id"):
        if prediction[field] != (SCHEMA_VERSION if field == "schema_version" else task[field]):
            raise ValueError("prediction/task identity mismatch")
    ranks = prediction["ranks"]
    if not isinstance(ranks, list) or len(ranks) > MAX_RANKS:
        raise ValueError("invalid ranks")
    if any(not isinstance(x, str) or x not in task["candidate_ids"] for x in ranks):
        raise ValueError("rank outside candidate set")
    if len(set(ranks)) != len(ranks):
        raise ValueError("duplicate ranked candidate")
    if type(prediction["abstained"]) is not bool:
        raise ValueError("abstained must be boolean")
    if prediction["abstained"] and ranks:
        raise ValueError("abstention cannot include ranked candidates")
    if not prediction["abstained"] and not ranks:
        raise ValueError("empty ranking must be an explicit abstention")
    reason = prediction["reason_code"]
    if not isinstance(reason, str) or reason not in {"NONE", "INSUFFICIENT_EVIDENCE", "OUT_OF_SCOPE", "NO_CANDIDATE", "MALFORMED_INPUT"}:
        raise ValueError("unsupported reason code")
    if prediction["abstained"] and reason == "NONE":
        raise ValueError("abstention requires a reason")
    if not prediction["abstained"] and reason != "NONE":
        raise ValueError("non-abstained prediction must use reason code NONE")
    if not isinstance(prediction["provenance"], dict):
        raise ValueError("prediction provenance is required")
    if "evidence_refs" in prediction and (not isinstance(prediction["evidence_refs"], list) or any(
        not isinstance(x, str) or not x for x in prediction["evidence_refs"]
    )):
        raise ValueError("invalid evidence_refs")
    return prediction


def evaluate(tasks, predictions, ground_truth, ks=(1, 3, 5)):
    """Score only in the evaluator boundary; ground_truth is never passed to prediction code."""
    if not isinstance(tasks, list) or not 1 <= len(tasks) <= MAX_TASKS:
        raise ValueError("invalid task collection")
    if not isinstance(predictions, list) or not isinstance(ground_truth, dict):
        raise ValueError("invalid evaluation inputs")
    validated_tasks = [validate_task(task) for task in tasks]
    case_ids = [task["case_id"] for task in validated_tasks]
    if len(set(case_ids)) != len(case_ids):
        raise ValueError("duplicate task case_id")
    if not isinstance(ks, (list, tuple)) or not ks or any(
        type(k) is not int or k < 1 or k > MAX_RANKS for k in ks
    ) or len(set(ks)) != len(ks):
        raise ValueError("invalid k values")
    by_id = {}
    malformed = 0
    task_by_id = {task["case_id"]: task for task in validated_tasks}
    for pred in predictions:
        try:
            case_id = pred.get("case_id") if isinstance(pred, dict) else None
            if not isinstance(case_id, str) or case_id not in task_by_id or case_id in by_id:
                raise ValueError("unknown or duplicate prediction")
            by_id[case_id] = validate_prediction(pred, task_by_id[case_id])
        except (ValueError, TypeError, AttributeError):
            malformed += 1
    eligible = [case_id for case_id in task_by_id if case_id in ground_truth]
    if not eligible:
        raise ValueError("no eligible ground-truth cases")
    hits = Counter()
    reciprocal = 0.0
    abstained = 0
    missing = 0
    for case_id in eligible:
        truth = ground_truth[case_id]
        if not isinstance(truth, str) or truth not in task_by_id[case_id]["candidate_ids"]:
            raise ValueError("invalid evaluator ground truth")
        pred = by_id.get(case_id)
        if pred is None:
            missing += 1
            continue
        if pred["abstained"]:
            abstained += 1
            continue
        ranks = pred["ranks"]
        if truth in ranks:
            position = ranks.index(truth) + 1
            reciprocal += 1.0 / position
            for k in ks:
                if position <= k:
                    hits[k] += 1
    n = len(eligible)
    return {
        "schema_version": SCHEMA_VERSION,
        "classification": "OFFLINE_SYNTHETIC_FIXTURE_EVALUATION",
        "eligible_cases": n,
        "predicted_cases": len(by_id),
        "missing_predictions": missing,
        "malformed_or_duplicate_predictions": malformed,
        "abstained_cases": abstained,
        "metrics": {
            **{"hit_at_%d" % k: round(hits[k] / n, 6) for k in ks},
            "mrr": round(reciprocal / n, 6),
        },
        "denominator": "all eligible cases; missing and abstained count as zero",
        "task_digest": digest(tasks),
        "prediction_digest": digest(predictions),
        "ground_truth_digest": digest(ground_truth),
        "operational_decision": "DENY",
        "production_authorized": False,
        "causality_established": False,
    }
