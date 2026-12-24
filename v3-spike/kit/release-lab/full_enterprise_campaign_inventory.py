"""Prepare a campaign inventory from the verified Full Enterprise receiver.
No Docker mutation, no historical receipt fabrication, no production authority.
Called only after cold_module.admit and independent cold readback.
"""
from oci_transport import require, ENTERPRISE_CONSOLE_SERVICES, BUSINESS_SERVICES
import json

APPLIANCES = {"e17-target", "capacity-client", "enterprise-owner", "enterprise-browser"}
TECHNICAL = ENTERPRISE_CONSOLE_SERVICES - APPLIANCES

def campaign_inventory(bom, images, receipt, admission, source, producer_run, daemon, bom_sha):
    require(receipt["classification"] == "V3_FULL_ENTERPRISE_COLD_OCI_READBACK_ONLY"
            and receipt["result"] == "PASS" and receipt["images"] == 24
            and receipt["application_containers_started"] == 0
            and receipt["signature_verified"] is True and receipt["support_verified"] is True
            and receipt["sbom_verified"] is True and receipt["production_authorized"] is False
            and receipt["producer_daemon"] != daemon, "cold receiver contract")
    require(admission["classification"] == "FULL_ENTERPRISE_APPLIANCE_ADMISSION_ONLY"
            and admission["result"] == "PASS"
            and admission["appliance_campaign_executed"] is False
            and admission["production_authorized"] is False, "appliance admission contract")
    for record in (receipt, admission):
        require(record["source_sha"] == source and record["producer_run"] == producer_run
                and record["receiver_daemon"] == daemon and record["bom_sha256"] == bom_sha,
                "receiver identity")
    require(bom["source_sha"] == source and bom["production_authorized"] is False
            and set(bom["images"]) == set(images) == TECHNICAL | APPLIANCES | BUSINESS_SERVICES,
            "full image inventory")
    require(admission["appliances"] == {k: images[k] for k in APPLIANCES}, "appliance identity")
    for name, row in images.items():
        require(row["reference"] == bom["images"][name]["reference"]
                and row["config_digest"] == bom["images"][name]["config_digest"], "image identity")
    return {"classification": "FULL_ENTERPRISE_CAMPAIGN_INVENTORY_ONLY",
            "source_sha": source, "producer_run": producer_run, "receiver_daemon": daemon,
            "bom_sha256": bom_sha,
            "images": {k: {**bom["images"][k], "engine_image_id": images[k]["engine_image_id"]}
                       for k in sorted(TECHNICAL)},
            "appliances": admission["appliances"], "production_authorized": False,
            "campaign_executed": False}
