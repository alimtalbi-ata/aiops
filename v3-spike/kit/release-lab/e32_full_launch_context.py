"""Private E32 launcher handoff; requires fresh evidence from the local receiver."""
from importlib import import_module

from oci_transport import require


def prepare_launch_context(args, cold, *, source, producer_run, receiver_daemon):
    """Call the admission path in-process; never accept an archived plan as input."""
    require(type(source) is str and source == cold.SOURCE
            and type(producer_run) is int and producer_run == cold.PRODUCER_RUN,
            "foreign E32 launcher tuple")
    require(type(receiver_daemon) is str and receiver_daemon
            and receiver_daemon != args.producer_daemon, "invalid E32 receiver daemon")
    docker = cold.docker
    info = ("info", "--format", "{{.ID}}")
    require(docker(*info) == receiver_daemon, "E32 launcher daemon changed before admission")
    reader = import_module("e32-full-cold-readback")
    plan = reader.full_overlay(args, cold, probe_owner=True)
    witness, owner = plan["cold_preflight"], plan["owner_import_only"]
    require(plan["classification"] == "E32_FULL_SIGNED_RECEIVER_LOCAL_OVERLAY_ONLY"
            and owner["classification"] == "V3_E32_FULL_OWNER_IMPORT_ONLY"
            and witness["receiver_daemon"] == owner["receiver_daemon"] == receiver_daemon
            and plan["source_sha"] == witness["source_sha"] == owner["source_sha"] == source
            and plan["producer_run"] == witness["producer_run"] == owner["producer_run"] == producer_run
            and plan["bom_sha256"] == args.bom_sha and plan["archive_sha256"] == args.archive_sha
            and witness["images"] == 24 and witness["application_containers_started"] == 0
            and owner["service_started"] is False
            and all(x["action_authorized"] is x["runtime_qualified"] is False
                    for x in (plan, witness, owner)) and plan["production_authorized"] is False,
            "foreign E32 launcher handoff")
    require(docker(*info) == receiver_daemon, "E32 launcher daemon changed after admission")
    return plan
