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


def launcher_preflight(cold, pins_path):
    """Load pins from the receiver checkout, not from downloaded support or CLI inputs."""
    from types import SimpleNamespace
    from distribution_manifest import read_regular
    from oci_transport import parse

    pins = parse(read_regular(pins_path, 8192))
    source = pins["source_sha"]
    require(source == pins["producer_checkout_sha"] == cold.SOURCE
            and pins["producer_run"] == cold.PRODUCER_RUN, "foreign receiver checkout pin")
    out = cold.ROOT / "full-receiver-proof"
    require(out.resolve() == out and out.is_dir(), "foreign cold proof directory")
    cold_receipt = parse(read_regular(out / "receipt.json", 8192))
    args = SimpleNamespace(key_sha=pins["public_der_sha256"],
                           producer_daemon=pins["producer_daemon_id"],
                           bom_sha=pins["bom_sha256"], archive_sha=pins["content_tar_sha256"])
    plan = prepare_launch_context(args, cold, source=source, producer_run=pins["producer_run"],
                                  receiver_daemon=cold_receipt["receiver_daemon"])
    return {k: plan[k] for k in ("classification", "source_sha", "producer_run",
                                 "bom_sha256", "archive_sha256",
                                 "signed_compose_sha256", "start_services",
                                 "owner_import_only", "action_authorized",
                                 "production_authorized", "runtime_qualified")} | {
        "receiver_daemon": plan["cold_preflight"]["receiver_daemon"],
        "launch_preflight_only": True, "application_containers_started": 0,
    }


if __name__ == "__main__":
    import json
    from pathlib import Path

    root = Path(__file__).resolve().parents[3]
    cold = import_module("full-enterprise-cold-oci")
    pins_path = root / ".github/lab-pins/full-enterprise-b812ad4b-capture-fix.json"
    print(json.dumps(launcher_preflight(cold, pins_path), sort_keys=True))
