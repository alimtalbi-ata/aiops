"""V1 read-only incident adapter boundary for B/C integration in disposable LAB.

This module NEVER authorizes or runs remediation. Only C's separate trusted
Policy/HITL/Worker workflow may admit an action. Digests detect accidental
modification; they are NOT signatures or proof of provenance.
"""

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import re
from typing import Any, Mapping, Protocol
from enterprise_incident_portfolio import list_enterprise_incidents

SCHEMA = "incident-adapter/v1"
LAB_CLASSIFICATION = "SYNTHETIC_LAB_ADAPTER_OBSERVATION"
ADVICE_CLASSIFICATION = "SYNTHETIC_LAB_ADAPTER_ADVICE"
UNKNOWN_INCIDENT = "UNKNOWN_INCIDENT"
# Discovery is not an execution registry. Preserve legacy adapter identifiers.
# An unknown classification is explicit; arbitrary unregistered IDs fail closed.
INCIDENT_TYPES = frozenset(row["incident_type"] for row in list_enterprise_incidents()) | frozenset({
    "CACHE_TIMEOUT", "BROKER_LAG", UNKNOWN_INCIDENT,
})
# Candidates are identifiers only. They are not capabilities or admission grants.
# HTTP uses an existing runtime-specific action; its ID requires C's mapping.
# Cache and broker have no executable action mapping in this contract.
KNOWN_LAB_CANDIDATES = {"DNS_SERVFAIL": frozenset({"RESET_LAB_DNS_FIXTURE"})}
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}\Z")
_SHA256 = re.compile(r"[a-f0-9]{64}\Z")


class ContractError(ValueError):
    """Fail-closed boundary rejection, not a remediation verdict."""


def _require(condition: bool, reason: str) -> None:
    if not condition:
        raise ContractError(reason)


def _id(value: Any, field: str) -> str:
    _require(type(value) is str and _ID.fullmatch(value) is not None, f"invalid {field}")
    return value


def _digest(value: Mapping[str, Any]) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                                     ensure_ascii=True, allow_nan=False).encode("ascii")).hexdigest()


def _signed_utc(value: Any, field: str) -> datetime:
    _require(type(value) is str and value.endswith("Z"), f"invalid {field}")
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError as exc:
        raise ContractError(f"invalid {field}") from exc
    _require(parsed.utcoffset().total_seconds() == 0, f"invalid {field}")
    return parsed


def _keys(data: Any, keys: set[str], label: str) -> Mapping[str, Any]:
    _require(isinstance(data, dict) and set(data) == keys, f"invalid {label} keys")
    return data


def _guarded(data: Mapping[str, Any]) -> None:
    _require(data["production_authorized"] is False and
             data["action_authorized"] is False and
             data["operational_decision"] == "DENY", "unsafe authority flags")


@dataclass(frozen=True)
class EvidenceRef:
    ref_id: str
    sha256: str
    observed_at: str


@dataclass(frozen=True)
class Observation:
    tenant_id: str
    asset_id: str
    run_id: str
    incident_id: str
    incident_type: str
    window_start: str
    window_end: str
    evidence: tuple[EvidenceRef, ...]
    observation_sha256: str


@dataclass(frozen=True)
class Advice:
    observation_sha256: str
    state: str
    hypothesis: str | None
    resolution_candidate: str | None
    advice_sha256: str


class IncidentAdapter(Protocol):
    """B supplies raw facts and advisory proposals; neither can execute actions."""

    incident_type: str

    def observe(self, signals: Mapping[str, Any]) -> Mapping[str, Any]: ...

    def advise(self, observation: Observation) -> Mapping[str, Any]: ...


def validate_observation(
    raw: Mapping[str, Any], *, tenant_id: str, asset_id: str,
    run_id: str, now: datetime, max_age_seconds: int = 300,
) -> Observation:
    """Validate measured, bounded, digest-linked observation against trusted scope.

    Caller supplies trusted time and identities; LLM output never supplies them.
    Acceptance does not prove measurements are authentic or authorize actions.
    """
    fields = {"schema", "classification", "tenant_id", "asset_id", "run_id",
              "incident_id", "incident_type", "mode", "window_start", "window_end",
              "evidence", "production_authorized", "action_authorized",
              "operational_decision", "observation_sha256"}
    raw = _keys(raw, fields, "observation")
    _require(raw["schema"] == SCHEMA and raw["classification"] == LAB_CLASSIFICATION
             and raw["mode"] == "DEMO", "not a LAB observation")
    _guarded(raw)
    _require(type(max_age_seconds) is int and 0 < max_age_seconds <= 3600,
             "invalid age bound")
    _require(isinstance(now, datetime) and now.tzinfo is not None and
             now.utcoffset() is not None, "trusted timezone-aware now required")
    for field, expected in (("tenant_id", tenant_id), ("asset_id", asset_id),
                            ("run_id", run_id)):
        _require(_id(raw[field], field) == _id(expected, f"trusted {field}"),
                 f"{field} scope mismatch")
    _id(raw["incident_id"], "incident_id")
    _require(type(raw["incident_type"]) is str and raw["incident_type"] in INCIDENT_TYPES,
             "unknown incident type")
    start = _signed_utc(raw["window_start"], "window_start")
    end = _signed_utc(raw["window_end"], "window_end")
    age = (now.astimezone(timezone.utc) - end).total_seconds()
    _require(start <= end and 0 <= (end - start).total_seconds() <= 600
             and 0 <= age <= max_age_seconds, "stale, future or unbounded observation")
    rows = raw["evidence"]
    _require(type(rows) is list and 1 <= len(rows) <= 20, "invalid evidence count")
    evidence: list[EvidenceRef] = []
    for row in rows:
        row = _keys(row, {"ref_id", "sha256", "observed_at", "tenant_id",
                          "asset_id", "run_id"}, "evidence")
        for field, expected in (("tenant_id", tenant_id), ("asset_id", asset_id),
                                ("run_id", run_id)):
            _require(row[field] == expected, f"evidence {field} scope mismatch")
        stamp = _signed_utc(row["observed_at"], "evidence observed_at")
        _require(start <= stamp <= end, "evidence outside observation window")
        _require(type(row["sha256"]) is str and _SHA256.fullmatch(row["sha256"]),
                 "invalid evidence digest")
        evidence.append(EvidenceRef(_id(row["ref_id"], "evidence ref"),
                                    row["sha256"], row["observed_at"]))
    _require(len({e.ref_id for e in evidence}) == len(evidence), "duplicate evidence ref")
    supplied = raw["observation_sha256"]
    _require(type(supplied) is str and _SHA256.fullmatch(supplied) and
             _digest({k: v for k, v in raw.items() if k != "observation_sha256"}) == supplied,
             "observation digest mismatch")
    return Observation(raw["tenant_id"], raw["asset_id"], raw["run_id"],
                       raw["incident_id"], raw["incident_type"],
                       raw["window_start"], raw["window_end"], tuple(evidence), supplied)


def validate_advice(raw: Mapping[str, Any], observation: Observation) -> Advice:
    """Accept advisory data as candidate-only; unknown/dissent always abstains."""
    fields = {"schema", "classification", "observation_sha256", "state",
              "hypothesis", "resolution_candidate", "evidence_refs",
              "production_authorized", "action_authorized", "operational_decision",
              "advice_sha256"}
    raw = _keys(raw, fields, "advice")
    _require(raw["schema"] == SCHEMA and raw["classification"] == ADVICE_CLASSIFICATION,
             "not an adapter advice")
    _guarded(raw)
    _require(raw["observation_sha256"] == observation.observation_sha256,
             "stale or unrelated observation")
    refs = raw["evidence_refs"]
    _require(type(refs) is list and all(type(x) is str for x in refs)
             and refs == sorted(e.ref_id for e in observation.evidence),
             "evidence linkage mismatch")
    state = raw["state"]
    _require(state in ("UNKNOWN", "DISPUTED", "DIAGNOSIS_ONLY", "CANDIDATE_ONLY"), "invalid advice state")
    if state in ("DIAGNOSIS_ONLY", "CANDIDATE_ONLY"):
        _require(observation.incident_type != UNKNOWN_INCIDENT, "unknown incident must abstain")
        _require(type(raw["hypothesis"]) is str and
                 1 <= len(raw["hypothesis"]) <= 256, "missing hypothesis")
        if state == "DIAGNOSIS_ONLY":
            _require(raw["resolution_candidate"] is None, "diagnosis cannot propose an action")
        else:
            _require(type(raw["resolution_candidate"]) is str and raw["resolution_candidate"] in
                     KNOWN_LAB_CANDIDATES.get(observation.incident_type, frozenset()),
                     "candidate not declared for this incident type")
    else:
        _require(raw["hypothesis"] is None and raw["resolution_candidate"] is None,
                 "abstention may not recommend an action")
    supplied = raw["advice_sha256"]
    _require(type(supplied) is str and _SHA256.fullmatch(supplied) and
             _digest({k: v for k, v in raw.items() if k != "advice_sha256"}) == supplied,
             "advice digest mismatch")
    return Advice(observation.observation_sha256, state,
                  raw["hypothesis"], raw["resolution_candidate"], supplied)


def candidate_for_policy(observation: Observation, advice: Advice) -> dict[str, Any]:
    """Return non-executable handoff; C must independently resolve and authorize."""
    _require(type(observation) is Observation and type(advice) is Advice,
             "validated adapter records required")
    _require(type(observation.evidence) is tuple and
             all(type(e) is EvidenceRef for e in observation.evidence),
             "invalid evidence projection")
    # Frozen dataclasses are constructible and replaceable, not attestations.
    # Reconstruct the original canonical records before handing off. This is
    # an integrity and abstention check, NOT a new trusted freshness check.
    scope = {"tenant_id": observation.tenant_id, "asset_id": observation.asset_id,
             "run_id": observation.run_id}
    denied = {"production_authorized": False, "action_authorized": False,
              "operational_decision": "DENY"}
    raw_observation = {"schema": SCHEMA, "classification": LAB_CLASSIFICATION,
                       **scope, "incident_id": observation.incident_id,
                       "incident_type": observation.incident_type, "mode": "DEMO",
                       "window_start": observation.window_start, "window_end": observation.window_end,
                       "evidence": [{"ref_id": e.ref_id, "sha256": e.sha256,
                                     "observed_at": e.observed_at, **scope}
                                    for e in observation.evidence], **denied}
    # A directly constructed dataclass can have a valid recalculated digest
    # while violating the observation contract. Revalidate its structure and
    # bounded window, using the recorded end only as a historical reference.
    # This is NOT a fresh observation, trusted identity, or admission grant.
    raw_observation["observation_sha256"] = observation.observation_sha256
    _require(validate_observation(
        raw_observation, **scope,
        now=_signed_utc(observation.window_end, "window_end"),
    ) == observation, "observation projection mismatch")
    _require(advice.observation_sha256 == observation.observation_sha256,
             "cross-run candidate")
    raw_advice = {"schema": SCHEMA, "classification": ADVICE_CLASSIFICATION,
                  "observation_sha256": advice.observation_sha256, "state": advice.state,
                  "hypothesis": advice.hypothesis, "resolution_candidate": advice.resolution_candidate,
                  "evidence_refs": sorted(e.ref_id for e in observation.evidence),
                  "advice_sha256": advice.advice_sha256, **denied}
    _require(validate_advice(raw_advice, observation) == advice,
             "advice projection mismatch")
    return {"schema": SCHEMA, "tenant_id": observation.tenant_id,
            "asset_id": observation.asset_id, "run_id": observation.run_id,
            "incident_id": observation.incident_id,
            "incident_type": observation.incident_type,
            "observation_sha256": observation.observation_sha256,
            "advice_sha256": advice.advice_sha256,
            "state": advice.state, "resolution_candidate": advice.resolution_candidate,
            "action_authorized": False, "production_authorized": False,
            "operational_decision": "DENY", "worker_submission": None}
