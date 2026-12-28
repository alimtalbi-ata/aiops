"""Bind verified E36 evidence to existing historical hypotheses."""

from copy import deepcopy

from enterprise_context import digest
from historical_analyst_critic import assess
from e36_context_budget import build_context, canonical


def bind_historical_evidence(
    history,
    retrieved,
    *,
    byte_budget=32768
):
    baseline = assess(history)["analyst"]

    if baseline["candidates_truncated"]:
        raise ValueError("partial historical correlation")

    if type(retrieved) is not list or len(retrieved) > 20:
        raise ValueError("invalid E36 retrieval set")

    if (
        type(byte_budget) is not int
        or not 1 <= byte_budget <= 65536
    ):
        raise ValueError("invalid E36 budget")

    expected = {}
    candidates = {}

    for hypothesis in baseline["hypotheses"]:
        refs = (
            hypothesis["dependency_evidence"]
            + hypothesis["dependent_evidence"]
        )

        keys = set()

        for ref in refs:
            key = (ref["run_id"], ref["evidence_id"])
            sha = ref["payload_hash"]

            if key in expected and expected[key] != sha:
                raise ValueError("ambiguous historical hash")

            expected[key] = sha
            keys.add(key)

        candidates[hypothesis["hypothesis_id"]] = keys

    by_run = {}
    seen = set()

    for item in retrieved:
        if type(item) is not dict:
            raise ValueError("invalid E36 item")

        rid = item.get("run_id")
        eid = item.get("evidence_id")

        if not isinstance(rid, str) or not isinstance(eid, str):
            raise ValueError("invalid E36 identity")

        key = (rid, eid)

        if (
            key not in expected
            or key in seen
            or item.get("payload_hash") != expected[key]
        ):
            raise ValueError("unbound historical evidence")

        seen.add(key)
        by_run.setdefault(rid, []).append(deepcopy(item))

    result = {
        "classification": "SYNTHETIC_E36_HISTORICAL_BINDING",
        "correlation_sha256": baseline["correlation_sha256"],
        "production_authorized": False,
        "operational_decision": "DENY",
        "root_cause": "UNKNOWN",
        "causality_established": False,
        "runs": [],
        "candidates": [],
        "missing": [
            {
                "run_id": rid,
                "evidence_id": eid,
                "payload_hash": expected[(rid, eid)]
            }
            for rid, eid in sorted(set(expected) - seen)
        ]
    }

    for rid, items in sorted(by_run.items()):
        result["runs"].append(
            build_context(
                rid,
                items,
                byte_budget=65536
            )
        )

    for cid, keys in sorted(candidates.items()):
        result["candidates"].append({
            "candidate_id": cid,
            "evidence_refs": [
                {"run_id": rid, "evidence_id": eid}
                for rid, eid in sorted(keys)
            ]
        })

    while True:
        result.pop("binding_sha256", None)
        result["binding_sha256"] = digest(result)

        if len(canonical(result)) <= byte_budget:
            return result

        # Preserve identities and omission metadata.
        run = next(
            (
                r for r in reversed(result["runs"])
                if r["items"]
            ),
            None
        )

        if run is None:
            raise ValueError("E36 binding metadata exceeds budget")

        removed = run["items"].pop()

        run["omitted"].append({
            "evidence_id": removed["evidence_id"],
            "payload_hash": removed["payload_hash"],
            "reason": "GLOBAL_HISTORICAL_BUDGET"
        })
