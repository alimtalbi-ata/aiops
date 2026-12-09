"""Pure E32 admission at the boundary after a verified full OCI cold read.

Integration must use the existing admit() and collect local Docker observations
from the isolated rootless daemon. This module does not verify signatures,
inspect a daemon, start an application, or authorize a remediation.
"""
import re

from oci_transport import FULL_ENTERPRISE_SERVICES, require

CLASSIFICATION = "V3_FULL_ENTERPRISE_COLD_OCI_READBACK_ONLY"
SHA256 = re.compile(r"sha256:[0-9a-f]{64}")
SOURCE = re.compile(r"[0-9a-f]{40}")


def validate_cold_readback(*, receipt, admitted_bom, sealed, live_images,
                           source, producer_run, producer_daemon, bom_digest,
                           archive_digest, daemon_before, daemon_after,
                           containers, volumes):
    """Validate metadata and supplied live observations, before any app starts.

    admitted_bom is the parsed BOM returned by the existing signed admit().
    live_images maps each admitted role to a read-only Docker inspect row.
    containers and volumes are the complete lists on the disposable daemon.
    """
    require(type(containers) in (list, tuple) and not containers
            and type(volumes) in (list, tuple) and not volumes, "not a fresh application environment")
    images = validate_cold_identity(
        receipt=receipt, admitted_bom=admitted_bom, sealed=sealed, live_images=live_images,
        source=source, producer_run=producer_run, producer_daemon=producer_daemon,
        bom_digest=bom_digest, archive_digest=archive_digest,
        daemon_before=daemon_before, daemon_after=daemon_after)
    return {"classification": "V3_E32_FULL_COLD_METADATA_PREFLIGHT_ONLY",
            "source_sha": source, "producer_run": producer_run,
            "receiver_daemon": daemon_before, "images": len(images),
            "application_containers_started": 0, "action_authorized": False,
            "runtime_qualified": False, "production_authorized": False}


def validate_cold_identity(*, receipt, admitted_bom, sealed, live_images,
                           source, producer_run, producer_daemon, bom_digest,
                           archive_digest, daemon_before, daemon_after):
    """Check original cold provenance, not current app or volume emptiness."""
    require(type(source) is str and SOURCE.fullmatch(source)
            and type(producer_run) is int and producer_run > 0
            and all(type(d) is str and SHA256.fullmatch(d)
                    for d in (bom_digest, archive_digest)), "invalid pinned identity")
    require(all(type(s) is str and s and s == s.strip()
                for s in (producer_daemon, daemon_before, daemon_after))
            and producer_daemon != daemon_before == daemon_after, "not the same cold daemon")
    require(type(receipt) is dict, "malformed cold receipt")
    exact = {"classification": CLASSIFICATION, "result": "PASS",
             "source_sha": source, "producer_run": producer_run,
             "producer_daemon": producer_daemon, "receiver_daemon": daemon_before,
             "bom_sha256": bom_digest, "archive_sha256": archive_digest,
             "images": 24, "restored_manifests": 24, "application_containers_started": 0,
             "product_build": False, "signature_verified": True,
             "support_verified": True, "sbom_verified": True,
             "runtime_qualified": False, "cold_install_qualified": False,
             "production_authorized": False}
    require(set(receipt) == set(exact)
            and all(type(receipt[k]) is type(v) and receipt[k] == v
                    for k, v in exact.items()), "foreign or unqualified cold receipt")
    require(type(admitted_bom) is dict and admitted_bom.get("source_sha") == source
            and admitted_bom.get("production_authorized") is False,
            "foreign admitted BOM")
    images = admitted_bom.get("images")
    inventories = (images, sealed, live_images)
    require(all(type(rows) is dict and set(rows) == FULL_ENTERPRISE_SERVICES
                for rows in inventories), "wrong full image inventory")
    for role in sorted(FULL_ENTERPRISE_SERVICES):
        expected, transferred, local = (rows[role] for rows in inventories)
        require(all(type(row) is dict for row in (expected, transferred, local)),
                "malformed image entry")
        ref, config = expected.get("reference"), expected.get("config_digest")
        require(type(ref) is str and len(ref.split("@")) == 2 and ref.split("@")[0]
                and SHA256.fullmatch(ref.split("@")[1]) and type(config) is str
                and SHA256.fullmatch(config), "unsealed image reference")
        image_id = transferred.get("engine_image_id")
        require(set(transferred) == {"reference", "config_digest", "engine_image_id"}
                and transferred["reference"] == ref and transferred["config_digest"] == config
                and type(image_id) is str and SHA256.fullmatch(image_id),
                "foreign cold image entry")
        digests = local.get("RepoDigests")
        require(local.get("Id") == image_id and local.get("Os") == "linux"
                and local.get("Architecture") == "amd64" and type(digests) is list
                and ref in digests, "local image identity changed")
    return images
