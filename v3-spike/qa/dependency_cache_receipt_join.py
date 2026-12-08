"""Read-only receipt join for the isolated E32 cache recovery recipe."""
import argparse
import json
from pathlib import Path

from dependency_cache_policy_driver import CACHE_RESOURCE, validate_handoff
from dependency_component_archive import digest, require
from lab_service_dependency_fixtures import KINDS, verify_component
from worker.v3_autonomous_contract import match

CACHE = "CACHE_CONNECTION_FAILURE"
EVENTS = ("workflow_execution_started","activity_task_scheduled","activity_task_started",
          "activity_task_completed","workflow_execution_completed")
EXPECTED_VERDICTS = ("RECOVERED","NOT_RECOVERED")
_TEMPORAL_UUID = r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}"


def join(owner, driver, source_sha, expected_verdict):
    """Match one independently measured local outcome to one Temporal receipt.

    This does not read OCI, Policy, Core or Evidence, and does not qualify the
    deployment. The receiver must verify archive provenance and persisted state.
    """
    require(expected_verdict in EXPECTED_VERDICTS and type(owner) is dict and type(driver) is dict,
            "invalid recipe inputs")
    require(owner.get("classification") == "V3_E32_INDEPENDENT_CACHE_OWNER_ONLY"
            and owner.get("result") == "OWNER_WINDOW_CLOSED"
            and owner.get("scope") == "OWNER_AND_LOCAL_VERIFY_NOT_WORKFLOW"
            and owner.get("production_authorized") is False
            and owner.get("learn_eligible") is False and owner.get("l4_ready") is False
            and owner.get("worker_executions") is None and owner.get("temporal_executions") is None
            and type(owner.get("local_action_attempts")) is int and owner["local_action_attempts"] == 1
            and owner.get("model_mode") == "PINNED_REAL_MODELS"
            and type(owner.get("real_model_invocations")) is int and owner["real_model_invocations"] == 2,
            "owner profile or completion not verified")
    handoff = owner["owner_handoff"]
    validate_handoff(handoff, source_sha)
    require(source_sha == owner.get("source_sha") == driver.get("source_sha")
            and driver.get("classification") == "E32_CACHE_ACTION_HISTORY_RECIPE_ONLY"
            and driver.get("production_authorized") is False
            and driver.get("learn_eligible") is False and driver.get("verify_status") == "NOT_RUN",
            "foreign driver receipt")
    require(all(driver.get(k) == handoff[k] for k in ("run_id","incident_id","review_id",
            "target_id","resource","plan_sha256"))
            and match(driver.get("admission_id"),r"LAB-[a-f0-9]{32}")
            and match(driver.get("action_sha256"),r"[a-f0-9]{64}")
            and match(driver.get("policy_readback_sha256"),r"[a-f0-9]{64}"),
            "foreign owner or driver identity")
    history = driver["temporal_history"]
    require(type(history) is dict and history.get("classification") == "E32_TEMPORAL_SERVER_HISTORY"
            and history.get("workflow_id") == handoff["run_id"]
            and history.get("receipt_sha256") == driver["action_sha256"]
            and history.get("production_authorized") is False
            and type(history.get("activity_attempt")) is int and history["activity_attempt"] == 1
            and type(history.get("history_event_count")) is int
            and len(EVENTS) <= history["history_event_count"] <= 100
            and match(history.get("history_sha256"),r"[a-f0-9]{64}"), "invalid Temporal receipt")
    # Keep historical archives byte-compatible. A present native execution ID
    # must come from the already pinned history, not the business/workflow ID.
    execution = {}
    if "temporal_run_id" in history:
        native = history["temporal_run_id"]
        require(match(native, _TEMPORAL_UUID), "invalid native Temporal execution ID")
        execution = {"temporal_run_id":native}
    ids = history["event_ids"]
    links = history["activity_links"]
    require(type(ids) is dict and set(ids) == set(EVENTS)
            and all(type(ids[k]) is int and 0 < ids[k] <= history["history_event_count"] for k in EVENTS)
            and all(ids[a] < ids[b] for a,b in zip(EVENTS,EVENTS[1:])), "unexpected event sequence")
    require(type(links) is dict and links == {
        "scheduled_event_id":ids[EVENTS[1]],"completed_scheduled_event_id":ids[EVENTS[1]],
        "completed_started_event_id":ids[EVENTS[2]],"maximum_attempts":1,
        "workflow_type":"DependencyAutonomousRecoveryWorkflow","activity_type":"v3_dependency_autonomous_restore"}
        and all(type(links[k]) is int for k in ("scheduled_event_id","completed_scheduled_event_id",
                                              "completed_started_event_id","maximum_attempts")),
        "foreign or retried Temporal activity")
    phase = owner["owner_verify"]
    require(type(phase) is dict and set(phase) == {"status","verification"}
            and phase["status"] == "MEASURED", "missing independent measurement")
    stored = phase["verification"]
    require(type(stored) is dict and set(stored) == {"record","record_sha256"}
            and digest(stored["record"]) == stored["record_sha256"], "Verify receipt integrity")
    record = stored["record"]
    v = record["verification"]
    require(record.get("classification") == "SYNTHETIC_E32_LOCAL_VERIFY_RECORD"
            and record.get("production_authorized") is False and record.get("learn_eligible") is False
            and v.get("classification") == "SYNTHETIC_E32_LOCAL_FIXTURE_VERIFY"
            and v.get("incident_type") == CACHE and v.get("measurement_classification") == KINDS[CACHE]
            and all(v.get(k) == driver[k] for k in ("run_id","incident_id","review_id","target_id","admission_id"))
            and v.get("action_receipt_sha256") == driver["action_sha256"]
            and match(v.get("observation_sha256"),r"[a-f0-9]{64}")
            and v.get("fresh_post_action_observation") is True
            and all(v.get(k) is False for k in ("production_authorized","action_authorized",
                "worker_action_verified","causality_established","learn_eligible"))
            and v.get("operational_decision") == "DENY", "Verify receipt does not bind this action")
    metric = v["measurements"]
    require(type(metric) is dict and set(metric) == {"baseline","incident","after"}
            and verify_component(CACHE,metric["baseline"],metric["incident"],metric["after"])
                    == v["component_verdict"] == expected_verdict, "outcome does not match expected samples")
    return {"classification":"E32_CACHE_RECIPE_RECEIPTS_JOINED_ONLY","source_sha":source_sha,
            **{k:driver[k] for k in ("run_id","incident_id","review_id","target_id","admission_id",
                                    "plan_sha256","action_sha256","policy_readback_sha256")},
            "resource":CACHE_RESOURCE,"temporal_history_sha256":history["history_sha256"], **execution,
            "verify_record_sha256":stored["record_sha256"],"component_verdict":expected_verdict,
            "probe_successes":{k:p["successes"] for k,p in metric.items()},
            "canonical_evidence_qualified":False,"signed_installation_qualified":False,
            "production_authorized":False,"learn_eligible":False}


def bounded_json(path):
    def unique(items):
        data = {}
        for k,v in items:
            require(k not in data, "duplicate JSON key")
            data[k] = v
        return data
    with path.open("rb") as f:
        raw = f.read(262145)
    require(0 < len(raw) <= 262144, "receipt exceeds bound")
    return json.loads(raw, object_pairs_hook=unique)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-sha", required=True)
    parser.add_argument("--expected-verdict", choices=EXPECTED_VERDICTS, required=True)
    parser.add_argument("owner", type=Path)
    parser.add_argument("driver", type=Path)
    args = parser.parse_args()
    print(json.dumps(join(bounded_json(args.owner), bounded_json(args.driver),
                         args.source_sha,args.expected_verdict),sort_keys=True))


if __name__ == "__main__":
    main()
