"""Re-bind a full LAB receiver before private Core reconciliation."""
from importlib import import_module
from types import SimpleNamespace

from distribution_manifest import read_regular
from e32_cache_receiver_overlay import ROLES
from e32_full_owner_imports import MODULES
from e32_full_cold_metadata_preflight import validate_cold_identity
from oci_transport import digest, parse, require

CLAIM = "E32_FULL_SIGNED_CACHE_RECIPE_CLAIMED"


def load_full_context(root, private, pins_path, claim, *, source, producer, expected):
    cold = import_module("full-enterprise-cold-oci")
    from e32_named_release_context import selected,bind,pins_name,verify_pins
    if selected():
        require(pins_path.name==pins_name(),"foreign named receiver pins")
        cold=bind(cold)
    reader = import_module("e32-full-cold-readback")
    require(root == cold.ROOT and private.parent == root, "foreign receiver workspace")
    reader.require_isolated_ci(root, cold.docker)
    verify_pins(pins_path)
    pins = parse(read_regular(pins_path, 8192))
    args = SimpleNamespace(key_sha=pins["public_der_sha256"],
                           producer_daemon=pins["producer_daemon_id"],
                           bom_sha=pins["bom_sha256"], archive_sha=pins["content_tar_sha256"])
    daemon = cold.docker("info", "--format", "{{.ID}}")
    require(source == cold.SOURCE == pins["source_sha"] == pins["producer_checkout_sha"]
            and type(producer) is int and producer == cold.PRODUCER_RUN == pins["producer_run"]
            and claim["classification"] == CLAIM and claim["source_sha"] == source
            and claim["producer_run"] == producer and claim["receiver_daemon"] == daemon
            and claim["expected_verdict"] == expected and expected in ("RECOVERED","NOT_RECOVERED")
            and claim["bom_sha256"] == args.bom_sha and claim["archive_sha256"] == args.archive_sha
            and claim["production_authorized"] is False
            and claim["action_execution_attested"] is False, "foreign full recipe claim")
    raw = read_regular(private / "plan.json", 65536)
    require(digest(raw) == claim["plan_sha256"], "plan changed after the launcher claim")
    plan = parse(raw)
    w, owner = plan["cold_preflight"], plan["owner_import_only"]
    require(plan["classification"] == "E32_FULL_SIGNED_RECEIVER_LOCAL_OVERLAY_ONLY"
            and w["classification"] == "V3_E32_FULL_COLD_METADATA_PREFLIGHT_ONLY"
            and owner["classification"] == "V3_E32_FULL_OWNER_IMPORT_ONLY"
            and w["receiver_daemon"] == owner["receiver_daemon"] == daemon
            and plan["source_sha"] == w["source_sha"] == owner["source_sha"] == source
            and plan["producer_run"] == w["producer_run"] == owner["producer_run"] == producer
            and plan["bom_sha256"] == args.bom_sha and plan["archive_sha256"] == args.archive_sha
            and w["images"] == 24 and w["application_containers_started"] == 0
            and owner["service_started"] is False and owner["modules"] == sorted(MODULES)
            and plan["start_services"] == list(ROLES) and plan["production_authorized"] is False
            and all(x["action_authorized"] is x["runtime_qualified"] is False for x in (plan, w, owner)),
            "foreign full launch plan")
    signed, _, bom, _ = cold.admit(root, args)
    bundle = root / "receiver-inbox" / "bundle"
    support = read_regular(bundle / "console-distribution-manifest.json", 16 * 1024**2)
    require(digest(support) == signed["statement"]["support_manifest_sha256"]
            and plan["signed_compose_sha256"] == "sha256:"+parse(support)["files"]["compose.yml"]
            and owner["image"] == bom["images"]["enterprise-owner"]["reference"], "foreign signed plan")
    directory = root / "full-receiver-proof"
    require(directory.resolve() == directory and directory.is_dir(), "foreign proof directory")
    receipt = parse(read_regular(directory / "receipt.json", 8192))
    sealed = parse(read_regular(directory / "cold-images.json", 128 * 1024))
    local = {}
    for role, entry in sorted(bom["images"].items()):
        row, = parse(cold.docker("image", "inspect", entry["reference"]))
        local[role] = row
    validate_cold_identity(receipt=receipt, admitted_bom=bom, sealed=sealed, live_images=local,
        source=source, producer_run=producer, producer_daemon=args.producer_daemon,
        bom_digest=args.bom_sha, archive_digest=args.archive_sha,
        daemon_before=daemon, daemon_after=cold.docker("info", "--format", "{{.ID}}"))
    return receipt, sealed, bom
