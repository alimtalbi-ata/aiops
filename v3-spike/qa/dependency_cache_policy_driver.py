"""Single-case qualification driver for a disposable E32 cache owner.

Run separately from the owner. Policy alone issues an admission and the existing
Worker owns consumption. The result links a fixture action to Temporal history,
not recovery, Learn, readiness or a signed installation qualification.
"""
import asyncio
from copy import deepcopy
import json
import os
import sys
import time

from worker.v3_autonomous_contract import match, require
from worker.v3_dependency_transport import validate_dependency_args
from dependency_component_archive import digest

CACHE_RESOURCE = "NODE-CI-ENT-CACHE-PAY"
HANDOFF_FIELDS = {"classification","source_sha","review_id","run_id","incident_id",
                  "resource","target_id","plan_sha256","window_seconds",
                  "action_authorized","production_authorized"}


def validate_handoff(handoff, source_sha):
    require(type(handoff) is dict and set(handoff) == HANDOFF_FIELDS
            and match(source_sha,r"[a-f0-9]{40}") and handoff["source_sha"] == source_sha
            and handoff["classification"] == "E32_CACHE_POLICY_OWNER_READY_ONLY"
            and handoff["resource"] == CACHE_RESOURCE
            and match(handoff["review_id"],r"PAI-[a-f0-9]{32}")
            and match(handoff["run_id"],r"RUN-[A-F0-9]{16}")
            and match(handoff["incident_id"],r"INC-CI-INGEST-[a-f0-9]{32}")
            and match(handoff["target_id"],r"[a-f0-9]{32}")
            and match(handoff["plan_sha256"],r"[a-f0-9]{64}")
            and type(handoff["window_seconds"]) is int and 1 <= handoff["window_seconds"] <= 45
            and handoff["action_authorized"] is False and handoff["production_authorized"] is False)


async def drive(handoff, source_sha, issue, submit, read_action):
    handoff = deepcopy(handoff)
    validate_handoff(handoff, source_sha)
    deadline = time.monotonic() + handoff["window_seconds"]
    # No retry on exception or timeout; a response can be lost after a write.
    grant = await asyncio.wait_for(issue({"review_id":handoff["review_id"]}),
                                  timeout=min(12, handoff["window_seconds"]))
    require(type(grant) is dict and set(grant) == {"admission_id","admission_sha256"})
    args = dict(grant, review_id=handoff["review_id"], plan_sha256=handoff["plan_sha256"])
    validate_dependency_args(args)
    left = deadline - time.monotonic()
    require(left > 0)
    action, history = await asyncio.wait_for(submit(handoff["run_id"],args),timeout=left)
    left = deadline - time.monotonic()
    require(left > 0)
    persisted = await asyncio.wait_for(read_action(args["admission_id"]),timeout=left)
    require(action == persisted and type(action) is dict
            and all(action.get(k) == v for k,v in args.items())
            and action.get("classification") == "SYNTHETIC_E32_LOCAL_FIXTURE_ACTION"
            and action.get("status") == "FIXTURE_ACTION_COMPLETED"
            and match(action.get("policy_readback_sha256"),r"[a-f0-9]{64}")
            and all(action.get(k) is False for k in (
                "production_authorized","executed_on_host","learn_eligible","worker_action_verified"))
            and action.get("operational_decision") == "DENY")
    binding = action["binding"]
    require(type(binding) is dict and all(binding.get(k) == handoff[k] for k in (
                "review_id","run_id","incident_id","plan_sha256"))
            and binding.get("workflow_id") == handoff["run_id"]
            and binding.get("incident_type") == "CACHE_CONNECTION_FAILURE"
            and binding.get("lab_action") == {"action":"RESTORE_LAB_CACHE_PROXY",
                                              "resource":CACHE_RESOURCE,"target_id":handoff["target_id"]}
            and type(binding.get("max_attempts")) is int and binding["max_attempts"] == 1)
    require(type(history) is dict and history.get("classification") == "E32_TEMPORAL_SERVER_HISTORY"
            and history.get("workflow_id") == handoff["run_id"]
            and type(history.get("activity_attempt")) is int and history["activity_attempt"] == 1
            and history.get("receipt_sha256") == digest(action)
            and match(history.get("history_sha256"),r"[a-f0-9]{64}")
            and history.get("production_authorized") is False)
    return {"classification":"E32_CACHE_ACTION_HISTORY_RECIPE_ONLY",
            "source_sha":source_sha,"run_id":handoff["run_id"],"incident_id":handoff["incident_id"],
            "review_id":args["review_id"],"plan_sha256":args["plan_sha256"],
            "admission_id":args["admission_id"],"target_id":handoff["target_id"],
            "resource":CACHE_RESOURCE,"action_sha256":digest(action),
            "policy_readback_sha256":action["policy_readback_sha256"],
            "temporal_history":history,"verify_status":"NOT_RUN","production_authorized":False,
            "learn_eligible":False}


def cli_config():
    require(os.environ.get("AIOPS_V3_E32_CACHE_POLICY_DRIVER") == "1"
            and os.environ.get("AIOPS_LAB_AUTONOMY_PROFILE") == "E32_DISPOSABLE_DEPENDENCY_LAB_V1")
    source = os.environ.get("V3_CLIENT_SOURCE_SHA")
    tokens = tuple(os.environ.get(k) for k in (
        "V3_E32_CACHE_ISSUER_TOKEN","V3_LAB_TOKEN","V3_DEPENDENCY_READBACK_TOKEN"))
    require(match(source,r"[a-f0-9]{40}") and len(set(tokens)) == 3
            and all(match(t,r"[a-f0-9]{64}") for t in tokens)
            and all(os.environ.get(k) not in tokens for k in (
                "V3_E32_CACHE_CONSUMER_TOKEN","V3_E32_CACHE_OWNER_READER_TOKEN",
                "V3_DEPENDENCY_ACTIVITY_TOKEN","AIOPS_INTERNAL_TOKEN")))
    return source, tokens


def main():
    source, (issuer, worker_token, owner_reader) = cli_config()
    raw = sys.stdin.buffer.readline(4097)
    require(0 < len(raw) <= 4096 and raw.endswith(b"\n"))
    def no_duplicates(pairs):
        data = {}
        for k, v in pairs:
            require(k not in data)
            data[k] = v
        return data
    handoff = json.loads(raw, object_pairs_hook=no_duplicates)
    validate_handoff(handoff, source)
    from dependency_product_worker_campaign import worker_action
    from worker.v3_e17_activity import read_json

    async def issue(body):
        return await asyncio.to_thread(read_json,"policy",813,"POST",
            "/internal/e32-cache/issue",issuer,body,8)

    async def submit(rid, args):
        return await worker_action(rid,args,worker_token)

    async def read_action(aid):
        return await asyncio.to_thread(read_json,"dependency-target",818,"GET",
            "/internal/e32-cache/receipt/"+aid,owner_reader,None,3)

    print(json.dumps(asyncio.run(drive(handoff,source,issue,submit,read_action)),sort_keys=True))


if __name__ == "__main__":
    main()
