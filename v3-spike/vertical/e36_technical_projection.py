"""Bounded native technical observations for historical RAG."""

from copy import deepcopy

from enterprise_context import digest
from historical_analyst_critic import assess
from e36_context_budget import canonical
from e36_rag_projection import project, project_wire
from e36_technical_observations import extract_native


VERSION = "E36_TECHNICAL_V2"
MAX_CONTEXT_BYTES = 32768

OBSERVATION_FIELDS = {
    "evidence_id",
    "metric",
    "phase",
    "value",
    "unit",
    "measurement_verified",
    "causality_established"
}


def validate_observation(row):
    import math
    import re

    if type(row) is not dict or set(row) != OBSERVATION_FIELDS:
        raise ValueError("invalid technical observation schema")

    if (
        not isinstance(row["evidence_id"], str)
        or not re.fullmatch(
            r"EVD-[A-F0-9]{16}", row["evidence_id"]
        )
        or row["metric"] != "latency_ms"
        or row["phase"] not in (
            "baseline", "incident", "recovery"
        )
        or row["unit"] != "ms"
        or type(row["value"]) not in (int, float)
        or not 0 < row["value"] <= 86400000
        or not math.isfinite(row["value"])
        or row["measurement_verified"] is not True
        or row["causality_established"] is not False
    ):
        raise ValueError("invalid technical observation value")

    return row



def project_technical(history, context, retrieved):
    output = project(history, context, retrieved)

    baseline = assess(history)["analyst"]

    hypotheses = {
        h["hypothesis_id"]: h
        for h in baseline["hypotheses"]
    }

    items = {
        (item["run_id"], item["evidence_id"]): item
        for item in retrieved
    }

    for candidate in output["candidates"]:
        hypothesis = hypotheses[candidate["candidate_id"]]

        availability = {
            row["evidence_id"]: row["status"]
            for row in candidate["e36_evidence_availability"]
        }

        observations = {}

        for side in ("dependency", "dependent"):
            resource = hypothesis["candidate"][
                side + "_resource"
            ]

            for ref in hypothesis[side + "_evidence"]:
                eid = ref["evidence_id"]

                if availability[eid] != "VERIFIED":
                    continue

                item = items[(ref["run_id"], eid)]

                if "signal" not in item["payload"]:
                    continue

                observation = extract_native(
                    item, ref, resource=resource
                )

                if observation is None:
                    continue

                # Only measurements backed by validated samples.
                if observation["measurement_verified"] is not True:
                    continue

                row = {
                    "evidence_id": eid,
                    "metric": observation["metric"],
                    "phase": observation["phase"],
                    "value": observation["value"],
                    "unit": observation["unit"],
                    "measurement_verified": True,
                    "causality_established": False
                }

                if eid in observations and observations[eid] != row:
                    raise ValueError(
                        "conflicting technical observation"
                    )

                observations[eid] = row

        candidate["e36_technical_observations"] = [
            observations[eid]
            for eid in sorted(observations)
        ]

    output["e36_projection_version"] = VERSION

    if len(canonical(output)) > MAX_CONTEXT_BYTES:
        raise ValueError("E36 technical context exceeds budget")

    return output


def project_technical_wire(context, wire, maps):
    if context.get("e36_projection_version") != VERSION:
        raise ValueError("invalid technical projection version")

    metadata = deepcopy(context)
    metadata["e36_projection_version"] = "E36_METADATA_V1"

    output = project_wire(metadata, wire, maps)

    by_alias = {
        maps["candidate_id"][c["candidate_id"]]: c
        for c in context["candidates"]
    }

    for candidate in output["candidates"]:
        source = by_alias[candidate["candidate_id"]]

        allowed = {
            row["evidence_id"]
            for row in source["e36_evidence_availability"]
            if row["status"] == "VERIFIED"
        }

        rows = []
        seen = set()

        for observation in source["e36_technical_observations"]:
            validate_observation(observation)

            eid = observation["evidence_id"]

            if eid in seen:
                raise ValueError("duplicate technical observation")

            seen.add(eid)

            if observation["evidence_id"] not in allowed:
                raise ValueError("unbound technical observation")

            row = deepcopy(observation)

            row["evidence_id"] = maps["evidence_ids"][
                observation["evidence_id"]
            ]

            rows.append(row)

        candidate["e36_technical_observations"] = rows

    output["e36_projection_version"] = VERSION

    if len(canonical(output)) > MAX_CONTEXT_BYTES:
        raise ValueError("E36 technical wire exceeds budget")

    return output
