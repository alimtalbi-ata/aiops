"""E36 metadata-only projection for historical RAG."""

from copy import deepcopy

from enterprise_context import digest
from e36_historical_binding import bind_historical_evidence
from e36_context_budget import canonical


def project(history, context, retrieved, *, byte_budget=32768):
    binding = bind_historical_evidence(
        history, retrieved, byte_budget=byte_budget
    )

    if (
        context.get("classification")
        != "SYNTHETIC_RAG_MODEL_CONTEXT_E24"
        or context.get("production_authorized") is not False
        or context.get("correlation_sha256")
        != binding["correlation_sha256"]
    ):
        raise ValueError("unbound E36 RAG context")

    output = deepcopy(context)
    candidates = {
        c["candidate_id"]: c["evidence_refs"]
        for c in binding["candidates"]
    }

    if (
        len(output["candidates"]) != len(candidates)
        or {c["candidate_id"] for c in output["candidates"]}
        != set(candidates)
    ):
        raise ValueError("E36 candidate mismatch")

    # Evidence aliases must remain unique across all runs.
    owners = {}
    for refs in candidates.values():
        for ref in refs:
            eid = ref["evidence_id"]
            rid = ref["run_id"]
            if eid in owners and owners[eid] != rid:
                raise ValueError("ambiguous cross-run E36 evidence")
            owners[eid] = rid

    availability = {}

    for run in binding["runs"]:
        for item in run["items"]:
            availability[
                (run["run_id"], item["evidence_id"])
            ] = "VERIFIED"

        for item in run["omitted"]:
            availability[
                (run["run_id"], item["evidence_id"])
            ] = "OMITTED"

    for item in binding["missing"]:
        availability[
            (item["run_id"], item["evidence_id"])
        ] = "NOT_RETRIEVED"

    for candidate in output["candidates"]:
        refs = candidates[candidate["candidate_id"]]
        ids = [r["evidence_id"] for r in refs]

        if (
            len(ids) != len(set(ids))
            or sorted(ids) != candidate["evidence_ids"]
        ):
            raise ValueError("ambiguous E36 evidence aliases")

        candidate["e36_evidence_availability"] = [
            {
                "evidence_id": ref["evidence_id"],
                "status": availability[
                    (ref["run_id"], ref["evidence_id"])
                ]
            }
            for ref in refs
        ]

    output["e36_binding_sha256"] = binding["binding_sha256"]
    output["e36_projection_version"] = "E36_METADATA_V1"

    if len(canonical(output)) > 32768:
        raise ValueError("E36 RAG context exceeds budget")

    return output


def project_wire(context, wire, maps):
    if context.get("e36_projection_version") != "E36_METADATA_V1":
        raise ValueError("invalid E36 projection")

    output = deepcopy(wire)

    by_alias = {
        maps["candidate_id"][c["candidate_id"]]: c
        for c in context["candidates"]
    }

    if (
        len(output["candidates"]) != len(by_alias)
        or {c["candidate_id"] for c in output["candidates"]}
        != set(by_alias)
    ):
        raise ValueError("E36 wire candidate mismatch")

    for candidate in output["candidates"]:
        source = by_alias[candidate["candidate_id"]]

        rows = [
            {
                "evidence_id": maps["evidence_ids"][r["evidence_id"]],
                "status": r["status"]
            }
            for r in source["e36_evidence_availability"]
        ]

        if sorted(r["evidence_id"] for r in rows) != \
                sorted(candidate["evidence_ids"]):
            raise ValueError("E36 wire evidence mismatch")

        if any(r["status"] not in (
            "VERIFIED", "OMITTED", "NOT_RETRIEVED"
        ) for r in rows):
            raise ValueError("invalid E36 availability")

        candidate["e36_evidence_availability"] = rows

    output["e36_projection_version"] = "E36_METADATA_V1"

    if len(canonical(output)) > 32768:
        raise ValueError("E36 wire context exceeds budget")

    return output
