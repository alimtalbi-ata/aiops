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


def _pinned_plan(cold, pins_path):
    """Load pins from the receiver checkout, not from downloaded support or CLI inputs."""
    from types import SimpleNamespace
    from distribution_manifest import read_regular
    from oci_transport import parse

    from e32_named_release_context import verify_pins
    verify_pins(pins_path)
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
    return prepare_launch_context(args, cold, source=source, producer_run=pins["producer_run"],
                                  receiver_daemon=cold_receipt["receiver_daemon"])


def launcher_preflight(cold, pins_path):
    plan = _pinned_plan(cold, pins_path)
    return {k: plan[k] for k in ("classification", "source_sha", "producer_run",
                                 "bom_sha256", "archive_sha256",
                                 "signed_compose_sha256", "start_services",
                                 "owner_import_only", "action_authorized",
                                 "production_authorized", "runtime_qualified")} | {
        "receiver_daemon": plan["cold_preflight"]["receiver_daemon"],
        "launch_preflight_only": True, "application_containers_started": 0,
    }


_SQL_BIND_INPUTS = (
    "sql/001_schema.sql",
    "sql/004_operational_model.sql",
    "sql/008_event_idempotency.sql",
    "sql/poc-execution-receipts.sql",
)


def prepare_signed_sql_binds(bundle, expected_support, *, named_release=False):
    """Match the qualified full receiver's modes for the four signed SQL binds."""
    from contextlib import ExitStack
    import os
    import stat
    from distribution_manifest import read_regular
    from oci_transport import digest, parse

    raw = read_regular(bundle / "console-distribution-manifest.json", 16 * 1024**2)
    require(digest(raw) == expected_support, "foreign signed bind manifest")
    manifest = parse(raw)["files"]
    require(bundle.resolve() == bundle, "foreign bundle path")
    require(type(named_release) is bool,"explicit SQL profile")
    inputs=_SQL_BIND_INPUTS
    if named_release:
        from assemble import NAMED_SQL
        inputs=inputs+tuple("sql/"+name for name in NAMED_SQL)
    with ExitStack() as opened:
        files = []
        for name in inputs:
            p = bundle / name
            require(p.resolve() == p, "foreign signed SQL path")
            fd = os.open(p, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            opened.callback(os.close, fd)
            st = os.fstat(fd)
            require(stat.S_ISREG(st.st_mode) and st.st_uid == os.getuid()
                    and st.st_nlink == 1 and 0 < st.st_size <= 16 * 1024**2,
                    "foreign signed SQL file")
            with os.fdopen(os.dup(fd), "rb") as stream:
                contents = stream.read(16 * 1024**2 + 1)
            require(digest(contents) == "sha256:"+manifest[name], "foreign signed SQL digest")
            files.append(fd)
        # Match full-enterprise-combined-startup.py; do not broaden any directory.
        for fd in files:
            os.fchmod(fd, 0o644)


_EXERCISE_MARKERS = {
    "RECOVERED": "e32-b812ad4b-recovered-bindfix-activate.json",
    "NOT_RECOVERED": "e32-b812ad4b-nonrecovered-activate.json",
}


def claim_lab_recovery(cold, pins_path, marker_path, private, *, source, producer, expected, named_release=False):
    """Prepare a one-shot synthetic LAB claim; never issue a Policy grant."""
    import json
    from os import getuid
    from distribution_manifest import read_regular
    from e32_full_reconcile_context import CLAIM
    from oci_transport import digest

    root = cold.ROOT
    require(type(named_release) is bool,"explicit release profile")
    markers=_EXERCISE_MARKERS
    if named_release:
        from e32_named_release_context import markers as reviewed_markers, selected
        require(selected() and source==cold.SOURCE and producer==cold.PRODUCER_RUN,"named claim tuple")
        markers=reviewed_markers()
    require(expected in markers and source == cold.SOURCE and producer == cold.PRODUCER_RUN,
            "only the pinned single E32 exercise is allowed")
    require(marker_path == pins_path.with_name(markers[expected]),
            "foreign marker for the E32 verdict")
    require(private.parent == root and private.resolve() == private
            and private.name.startswith("e32-action-private."), "foreign claim directory")
    st = private.stat()
    require(st.st_uid == getuid() and st.st_mode & 0o777 == 0o700, "claim directory not private")
    require(read_regular(marker_path, 8192) == read_regular(pins_path, 8192),
            "missing or foreign one-shot activation marker")
    claim_dir = root / "e32-action-claimed"
    require(not claim_dir.exists() and not claim_dir.is_symlink(), "receiver already claimed")
    plan = _pinned_plan(cold, pins_path)
    daemon = plan["cold_preflight"]["receiver_daemon"]
    require(cold.docker("info", "--format", "{{.ID}}") == daemon, "receiver changed before reservation")
    raw = json.dumps(plan, sort_keys=True).encode()
    claim_dir.mkdir(mode=0o700)
    if named_release:
        prepare_signed_sql_binds(root/"receiver-inbox"/"bundle",plan["signed_support_sha256"],named_release=True)
    else:
        prepare_signed_sql_binds(root/"receiver-inbox"/"bundle",plan["signed_support_sha256"])
    # A partial claim is terminal for this isolated receiver.
    with (private / "plan.json").open("xb") as out:
        out.write(raw)
    with (private / "overlay.json").open("x") as out:
        json.dump(plan["compose_overlay"], out, sort_keys=True)
    with (claim_dir / "tuple.json").open("x") as out:
        json.dump({"classification":CLAIM, "source_sha":source, "producer_run":producer,
                   "receiver_daemon":daemon, "expected_verdict":expected,
                   "plan_sha256":digest(raw), "bom_sha256":plan["bom_sha256"],
                   "archive_sha256":plan["archive_sha256"], "action_execution_attested":False,
                   "production_authorized":False}, out, sort_keys=True)
    return daemon


if __name__ == "__main__":
    import json
    import os
    import sys
    from pathlib import Path

    root = Path(__file__).resolve().parents[3]
    cold = import_module("full-enterprise-cold-oci")
    from e32_named_release_context import selected, bind, pins_name, markers as reviewed_markers
    named_release=selected()
    if named_release:
        cold=bind(cold)
    pins_path=root/".github/lab-pins"/(pins_name() if named_release else "full-enterprise-b812ad4b-capture-fix.json")
    markers=reviewed_markers() if named_release else _EXERCISE_MARKERS
    if len(sys.argv) == 1:
        print(json.dumps(launcher_preflight(cold, pins_path), sort_keys=True))
    elif len(sys.argv) == 3 and sys.argv[1] == "--claim-lab-recovery":
        expected = os.environ["E32_SIGNED_EXPECTED_VERDICT"]
        require(expected in markers, "unknown E32 verdict")
        marker_path = pins_path.with_name(markers[expected])
        print(claim_lab_recovery(cold, pins_path, marker_path, Path(sys.argv[2]),
              source=os.environ["E32_SIGNED_EXPECTED_SOURCE_SHA"],
              producer=int(os.environ["E32_SIGNED_EXPECTED_PRODUCER_RUN"]),
              expected=os.environ["E32_SIGNED_EXPECTED_VERDICT"],named_release=named_release))
    else:
        raise SystemExit(2)
