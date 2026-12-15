"""Opt-in Compose LAB adapter. Only the private owner may consume Policy."""
import asyncio
from datetime import datetime, timezone
import os

from temporalio import activity
from temporalio.exceptions import ApplicationError

from worker.v3_autonomous_contract import match, require
from worker.v3_e17_activity import read_json
from worker.v3_novashop_transport import validate_args, validate_run

PROFILE = "NOVASHOP_S3_COMPOSE_DISPOSABLE_LAB_V1"
WORKFLOW = "NovaShopS3ComposeRecoveryWorkflow"
ACTIVITY = "v3_novashop_s3_compose_restore"
PREFIX = "/internal/novashop-s3-compose/"


def configured():
    env = os.environ
    action = env.get("V3_NOVASHOP_COMPOSE_ACTIVITY_TOKEN")
    reader = env.get("V3_NOVASHOP_COMPOSE_READBACK_TOKEN")
    internal = env.get("AIOPS_INTERNAL_TOKEN")
    return (env.get("AIOPS_V3_ENVIRONMENT") == "LAB"
            and env.get("AIOPS_LAB_AUTONOMY_PROFILE") == PROFILE
            and env.get("AIOPS_V3_BOUNDARY") == "1"
            and env.get("CORE_URL") == "http://core:810"
            and env.get("TEMPORAL_ADDRESS") == "temporal:7233"
            and env.get("AIOPS_V3_NOVASHOP_COMPOSE_TARGET") == "http://novashop-compose-owner:18190"
            and not env.get("AIOPS_V3_NOVASHOP_TARGET")
            and match(action, r"[a-f0-9]{64}") and match(reader, r"[a-f0-9]{64}")
            and match(internal, r"[!-~]{32,256}") and len({action, reader, internal}) == 3)


def transport():
    # Loaded only from the private image, never from a workflow parameter.
    require(configured())
    import compose_worker_transport as adapter
    require((adapter.PROFILE, adapter.WORKFLOW, adapter.ACTIVITY) == (PROFILE, WORKFLOW, ACTIVITY))
    return adapter


def read_core(rid):
    require(configured() and match(rid, r"RUN-[A-F0-9]{16}"))
    data = read_json("core", 810, "GET", "/api/noc/runs/" + rid + "?include_ingestion_scenario=true",
                     os.environ["AIOPS_INTERNAL_TOKEN"], timeout=3)
    require(data["data_classification"] == "SYNTHETIC_CANONICAL_RUN"
            and data["live_remediation_authorized"] is False
            and data["runtime_authenticated"] is False and data["tenant_acl_qualified"] is False)
    validate_run(data["run"], rid)
    return data["run"]


def read_owner(kind, aid):
    require(configured() and kind in ("admission", "effect") and match(aid, r"LAB-[a-f0-9]{32}"))
    return read_json("novashop-compose-owner", 18190, "GET", PREFIX + kind + "/" + aid,
                     os.environ["V3_NOVASHOP_COMPOSE_READBACK_TOKEN"], timeout=3)


def preflight(rid, args):
    # Reject a stale or unrelated grant before spending the unique Run ID.
    # The activity repeats these checks at dispatch time.
    validate_args(args)
    run = read_core(rid)
    transport().checked_state(read_owner("admission", args["admission_id"]), run, args,
                              consumed=False, now=lambda: datetime.now(timezone.utc))


def dispatch(body):
    require(configured() and match(body.get("workflow_id"), r"RUN-[A-F0-9]{16}"))
    validate_args({k: v for k, v in body.items() if k != "workflow_id"})
    return read_json("novashop-compose-owner", 18190, "POST", PREFIX + "restore",
                     os.environ["V3_NOVASHOP_COMPOSE_ACTIVITY_TOKEN"], body, timeout=20)


@activity.defn(name=ACTIVITY)
async def restore(args: dict) -> dict:
    info = activity.info()
    try:
        require(info.attempt == 1 and info.workflow_type == WORKFLOW
                and info.activity_type == ACTIVITY and info.task_queue == "aiops-v3-boundary"
                and info.workflow_namespace == "default" and not info.is_local)
        validate_args(args)
        return await asyncio.to_thread(
            transport().execute_transport, info.workflow_id, args, read_core=read_core, dispatch=dispatch,
            read_admission=lambda aid: read_owner("admission", aid),
            read_effect=lambda aid: read_owner("effect", aid),
        )
    except Exception:
        # Never publish a private response or suggest a retry after dispatch.
        raise ApplicationError("Compose effect unverified", non_retryable=True) from None
