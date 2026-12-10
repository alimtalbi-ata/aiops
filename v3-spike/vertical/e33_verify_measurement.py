"""Read-only E33 proxy measurement input, not canonical Verify or closure."""
from datetime import datetime
import re
from uuid import UUID

from lab_enterprise_component_proxies import N, count, digest, require


def is_hex(value, length):
    return type(value) is str and re.fullmatch(r"[a-f0-9]{" + str(length) + "}", value) is not None


def timestamp(value):
    require(type(value) is str, "missing timestamp")
    parsed = datetime.fromisoformat(value)
    require(parsed.utcoffset() is not None, "timezone required")
    return parsed


def bind(result, *, run_id, target_id, temporal_run_id, persisted_action_sha256):
    """Check one already-read result; caller independently obtains history and journal.

    UUID and action hash must come from the trusted Temporal history and durable
    attempt respectively, not from claims in the supplied workflow result.
    No call to Core, authorization, write, or canonical Verify is performed.
    """
    require(type(run_id) is str and re.fullmatch(r"RUN-[A-F0-9]{16}", run_id) is not None
            and is_hex(target_id, 32) and is_hex(persisted_action_sha256, 64),
            "independent Run, target and action hash required")
    require(type(temporal_run_id) is str and str(UUID(temporal_run_id)) == temporal_run_id
            and UUID(temporal_run_id).version == 4, "native Temporal UUID required")
    require(type(result) is dict and result.get("classification") == "N8N_E33_TEMPORAL_DISPOSABLE_FIXTURE_ONLY"
            and result.get("run_id") == run_id and result.get("canonical_verify") is False
            and result.get("production_authorized") is False, "foreign or promoted workflow result")
    action, check = result.get("effect"), result.get("readback")
    require(type(action) is dict and type(check) is dict, "action and measured readback required")
    binding, args = action.get("binding"), action.get("args")
    require(type(binding) is dict and type(args) is dict and type(binding.get("lab_action")) is dict
            and binding["lab_action"].get("target_id") == target_id
            and binding.get("run_id") == run_id and binding.get("workflow_id") == run_id
            and is_hex(args.get("plan_sha256"), 64)
            and binding.get("plan_sha256") == args["plan_sha256"], "action identity mismatch")
    admission = args.get("admission_id")
    require(type(admission) is str and re.fullmatch(r"LAB-[a-f0-9]{32}", admission) is not None
            and action.get("classification") == "N8N_E33_LOCAL_FIXTURE_ACTION_ONLY"
            and action.get("status") == "FIXTURE_ACTION_COMPLETED"
            and action.get("executed_on_host") is False
            and action.get("worker_action_verified") is False
            and action.get("production_authorized") is False, "action not in disposable scope")
    require(check.get("classification") == "N8N_E33_LOCAL_PHYSICAL_READBACK_ONLY"
            and check.get("run_id") == run_id and check.get("target_id") == target_id
            and check.get("admission_id") == admission
            and check.get("action_sha256") == digest(action) == persisted_action_sha256
            and check.get("canonical_verify") is False and check.get("production_authorized") is False,
            "readback not bound to the persisted action")
    probe = check.get("probe")
    require(type(probe) is dict and set(probe) == {"samples", "observed_at"}
            and timestamp(probe["observed_at"]) >= timestamp(action.get("completed_at"))
            and type(probe["samples"]) is list and all(type(row) is dict for row in probe["samples"]),
            "invalid post-action probe")
    measured = count(probe)
    verdict = "RECOVERED" if measured == N else "NOT_RECOVERED"
    require(type(check.get("successes")) is int and check["successes"] == measured
            and check.get("state") == verdict, "claimed recovery contradicts raw measurements")
    return {"classification": "V3_E33_DISPOSABLE_VERIFY_INPUT_ONLY", "run_id": run_id,
            "temporal_run_id": temporal_run_id, "target_id": target_id, "admission_id": admission,
            "action_sha256": persisted_action_sha256, "probe_sha256": digest(probe),
            "measured_successes": measured, "sample_count": N, "measured_verdict": verdict,
            "canonical_verify": False, "core_written": False, "production_authorized": False}
