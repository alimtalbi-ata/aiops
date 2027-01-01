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
MAX_RECORD_BYTES = 65536
MAX_PROVENANCE_BYTES = 8192
MAX_JSON_DEPTH = 16
MAX_JSON_NODES = 20000
MAX_TEXT_CHARS = 8192


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def digest(value):
    return hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()


def _bounded_json(value, *, max_bytes=MAX_RECORD_BYTES):
    """Bound untrusted nested metadata before canonical hashing or evaluation."""
    nodes = 0

    def visit(item, depth):
        nonlocal nodes
        nodes += 1
        if nodes > MAX_JSON_NODES or depth > MAX_JSON_DEPTH:
            raise ValueError("metadata exceeds structural limits")
        if isinstance(item, dict):
            if len(item) > 1024 or any(not isinstance(key, str) or len(key) > 256 for key in item):
                raise ValueError("metadata object exceeds limits")
            for child in item.values():
                visit(child, depth + 1)
        elif isinstance(item, (list, tuple)):
            if len(item) > MAX_TASKS:
                raise ValueError("metadata list exceeds limits")
            for child in item:
                visit(child, depth + 1)
        elif isinstance(item, str):
            if len(item) > MAX_TEXT_CHARS:
                raise ValueError("metadata string exceeds limit")
        elif item is not None and type(item) not in (bool, int, float):
            raise ValueError("metadata contains a non-JSON value")

    visit(value, 0)
    try:
        size = len(_canonical(value).encode("utf-8"))
    except (TypeError, ValueError, RecursionError) as exc:
        raise ValueError("metadata is not canonical JSON") from exc
    if size > max_bytes:
        raise ValueError("metadata exceeds byte limit")
    return value


def _normalized_key(key):
    return re.sub(r"[^a-z0-9]+", "_", str(key).strip().lower()).strip("_")


def _reject_answer_reference(value):
    """Reject answer-bearing paths even when hidden in URL-encoded metadata values."""
    if not isinstance(value, str) or len(value) > 4096:
        raise ValueError("invalid reference metadata")
    decoded = value
    for _ in range(3):
        decoded = unquote(decoded)
    normalized = decoded.replace("\\", "/").lower()
    tokens = set(re.findall(r"[a-z0-9]+", normalized))
    if (tokens.intersection({"answer", "answers", "label", "labels", "ground", "truth",
                             "expected", "root", "cause", "target", "fault", "type"})
            or "record.csv" in normalized or "ground_truth" in normalized
            or "groundtruth" in normalized):
        raise ValueError("answer-bearing reference is forbidden")


def _reject_provenance_references(value):
    """Inspect provenance fields that can name files, URLs, datasets or artifacts."""
    if isinstance(value, dict):
        for key, child in value.items():
            normalized = _normalized_key(key)
            is_reference = any(token in normalized for token in
                               ("path", "url", "uri", "ref", "file", "artifact", "dataset", "repository"))
            if is_reference and isinstance(child, str):
                _reject_answer_reference(child)
            else:
                _reject_provenance_references(child)
    elif isinstance(value, (list, tuple)):
        for child in value:
            _reject_provenance_references(child)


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
    _bounded_json(task)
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
    provenance = task["provenance"]
    if (not isinstance(provenance, dict)
            or not isinstance(provenance.get("source_commit"), str)
            or not provenance["source_commit"].strip()
            or len(provenance["source_commit"]) > 256
            or not isinstance(provenance.get("license_status"), str)
            or not provenance["license_status"].strip()
            or len(provenance["license_status"]) > 128):
        raise ValueError("provenance requires bounded source_commit and license_status")
    _bounded_json(provenance, max_bytes=MAX_PROVENANCE_BYTES)
    _reject_provenance_references(provenance)
    if "task_view_ref" in task:
        ref = task["task_view_ref"]
        if not isinstance(ref, str) or not ref or len(ref) > 2048:
            raise ValueError("invalid task_view_ref")
        _reject_answer_reference(ref)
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
    _bounded_json(prediction)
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
    provenance = prediction["provenance"]
    if (not isinstance(provenance, dict)
            or not isinstance(provenance.get("adapter"), str)
            or not provenance["adapter"].strip() or len(provenance["adapter"]) > 128):
        raise ValueError("prediction provenance requires adapter identity")
    _bounded_json(provenance, max_bytes=MAX_PROVENANCE_BYTES)
    _reject_provenance_references(provenance)
    for field in ("model", "usage"):
        if field in prediction and not isinstance(prediction[field], dict):
            raise ValueError("model and usage metadata must be objects")
    if "evidence_refs" in prediction and (
        not isinstance(prediction["evidence_refs"], list)
        or len(prediction["evidence_refs"]) > MAX_RANKS
        or any(not isinstance(x, str) or not x or len(x) > 256 for x in prediction["evidence_refs"])
        or len(set(prediction["evidence_refs"])) != len(prediction["evidence_refs"])
    ):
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
