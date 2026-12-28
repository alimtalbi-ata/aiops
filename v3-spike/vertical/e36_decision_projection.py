"""Metadata-only E36 decision handoff."""

import re
from enterprise_context import digest
from copy import deepcopy
from e36_technical_projection import validate_observation

VERSIONS = {
    "E36_METADATA_V1": "E36_V1",
    "E36_TECHNICAL_V2": "E36_V2"
}

STATUSES = {
    "VERIFIED", "OMITTED", "NOT_RETRIEVED"
}


def project_e36(record, context, decision):

    if "e36_projection_version" not in context:
        return None

    if (
        context["e36_projection_version"] not in VERSIONS
        or context.get("production_authorized") is not False
        or digest(context) != record["context_sha256"]
        or decision["context_sha256"] != record["context_sha256"]
        or context["correlation_sha256"] != record["correlation_sha256"]
        or any(
            r["prompt_version"] != VERSIONS[context["e36_projection_version"]]
            for r in record["invocations"]
        )
    ):
        raise ValueError("unbound E36 decision context")

    selected = {
        row["candidate_id"]
        for role in ("analyst", "critic")
        if (row := decision.get(role)) is not None
        and row["candidate_id"] is not None
    }

    rows = []

    for candidate in context["candidates"]:
        cid = candidate["candidate_id"]

        if cid not in selected:
            continue

        rows.append({
            "candidate_id": cid,
            "availability": [
                {
                    "evidence_id": item["evidence_id"],
                    "status": item["status"]
                }
                for item in candidate[
                    "e36_evidence_availability"
                ]
            ]
        })

        if context["e36_projection_version"] == "E36_TECHNICAL_V2":
            rows[-1]["technical_observations"] = deepcopy(
                candidate["e36_technical_observations"]
            )

    result = {
        "version": context["e36_projection_version"],
        "binding_sha256": context["e36_binding_sha256"],
        "context_sha256": record["context_sha256"],
        "candidates": rows
    }

    validate_e36_projection(
        {**decision, "e36_evidence": result},
        {**record, "e36_projection_sha256": digest(result)}
    )

    return result


def validate_e36_projection(decision, record):

    value = decision.get("e36_evidence")

    enabled = any(
        r["prompt_version"] in VERSIONS.values()
        for r in record["invocations"]
    )

    bound = "e36_projection_sha256" in record

    if value is None:
        if enabled or bound:
            raise ValueError("missing E36 decision projection")
        return

    if not bound:
        raise ValueError("missing E36 projection digest")

    if digest(value) != record["e36_projection_sha256"]:
        raise ValueError("E36 projection digest mismatch")

    if (
        type(value) is not dict
        or set(value) != {
            "version", "binding_sha256",
            "context_sha256", "candidates"
        }
        or value["version"] not in VERSIONS
        or value["context_sha256"] != record["context_sha256"]
        or not isinstance(value["binding_sha256"], str)
        or not re.fullmatch(
            r"[a-f0-9]{64}", value["binding_sha256"]
        )
        or any(
            r["prompt_version"] != VERSIONS[value["version"]]
            for r in record["invocations"]
        )
    ):
        raise ValueError("invalid E36 projection")

    expected = {}

    for role in ("analyst", "critic"):
        row = decision.get(role)

        if row is not None and row["candidate_id"] is not None:
            cid = row["candidate_id"]
            ids = set(row["evidence_ids"])

            if cid in expected and expected[cid] != ids:
                raise ValueError("conflicting E36 citations")

            expected[cid] = ids

    seen = set()

    if type(value["candidates"]) is not list:
        raise ValueError("invalid E36 candidates")

    technical = value["version"] == "E36_TECHNICAL_V2"
    fields = {"candidate_id", "availability"}

    if technical:
        fields.add("technical_observations")

    for candidate in value["candidates"]:

        if (
            type(candidate) is not dict
            or set(candidate) != fields
        ):
            raise ValueError("invalid E36 candidate")

        cid = candidate["candidate_id"]

        if cid not in expected or cid in seen:
            raise ValueError("foreign E36 candidate")

        seen.add(cid)
        ids = set()

        if type(candidate["availability"]) is not list:
            raise ValueError("invalid E36 availability")

        for item in candidate["availability"]:
            if (
                type(item) is not dict
                or set(item) != {"evidence_id", "status"}
                or item["status"] not in STATUSES
                or item["evidence_id"] not in expected[cid]
                or item["evidence_id"] in ids
            ):
                raise ValueError("invalid E36 evidence")

            ids.add(item["evidence_id"])

        if ids != expected[cid]:
            raise ValueError("incomplete E36 evidence")

        if technical:
            observations = candidate["technical_observations"]

            if type(observations) is not list:
                raise ValueError("invalid technical observations")

            verified = {
                item["evidence_id"]
                for item in candidate["availability"]
                if item["status"] == "VERIFIED"
            }

            observed = set()

            for row in observations:
                validate_observation(row)
                eid = row["evidence_id"]

                if eid not in verified or eid in observed:
                    raise ValueError("unbound technical observation")

                observed.add(eid)

    if seen != set(expected):
        raise ValueError("incomplete E36 candidates")
