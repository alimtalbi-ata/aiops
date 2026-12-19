"""Receiver-side campaign preflight; does not launch containers."""
import hashlib
import json
import os
import pathlib
import subprocess
from oci_transport import require
from full_enterprise_campaign_recipe import render_campaign

def prepare(root, admission, inventory, receipt, bundle):
    root, bundle = pathlib.Path(root), pathlib.Path(bundle)
    require(os.getenv("GITHUB_ACTIONS") == "true" and
            os.getenv("RUNNER_ENVIRONMENT") == "github-hosted" and os.getuid() != 0,
            "isolated CI only")
    require(root == pathlib.Path("/tmp/aiops-v3-rootless-ci") and root.resolve() == root
            and root.stat().st_uid == os.getuid() and root.stat().st_mode & 0o777 == 0o700,
            "private root")
    require(os.getenv("DOCKER_HOST") == f"unix:///run/user/{os.getuid()}/docker.sock",
            "private socket")
    def docker(*args):
        return subprocess.check_output(["docker", *args], text=True, timeout=60).strip()
    require("name=rootless" in docker("info", "--format", "{{json .SecurityOptions}}")
            and docker("info", "--format", "{{.DockerRootDir}}") == str(root/"docker-data"),
            "private daemon")
    require(not docker("container", "ls", "-aq") and not docker("volume", "ls", "-q"),
            "fresh application environment")
    require(bundle == root/"receiver-inbox/bundle" and bundle.resolve() == bundle,
            "signed bundle location")
    require(inventory["classification"] == "FULL_ENTERPRISE_CAMPAIGN_INVENTORY_ONLY"
            and inventory["campaign_executed"] is False
            and inventory["production_authorized"] is False, "inventory contract")
    for key in ("source_sha", "producer_run", "receiver_daemon", "bom_sha256"):
        require(inventory[key] == admission[key] == receipt[key], "receiver identity")
    require(inventory["receiver_daemon"] == docker("info", "--format", "{{.ID}}"),
            "receiver daemon changed")
    for row in (inventory["images"] | inventory["appliances"]).values():
        require(docker("image", "inspect", "--format", "{{.Id}}", row["reference"])
                == row["engine_image_id"], "local image changed")
    require(receipt["classification"] == "V3_FULL_ENTERPRISE_COLD_OCI_READBACK_ONLY"
            and receipt["result"] == "PASS" and receipt["images"] == 24
            and receipt["application_containers_started"] == 0
            and receipt["signature_verified"] is True and receipt["support_verified"] is True
            and receipt["sbom_verified"] is True and receipt["production_authorized"] is False
            and receipt["producer_daemon"] != receipt["receiver_daemon"], "cold receipt contract")
    require(admission["classification"] == "FULL_ENTERPRISE_APPLIANCE_ADMISSION_ONLY"
            and admission["result"] == "PASS" and admission["production_authorized"] is False
            and admission["appliance_campaign_executed"] is False
            and admission["appliances"] == inventory["appliances"], "appliance contract")
    require(set(admission["recipes"]) == {"enterprise_oci_campaign.sh",
            "compose.enterprise-proxy-lab.yml", "compose.gamma-history-lab.yml"}, "recipe closure")
    for name, digest in admission["recipes"].items():
        path = bundle/name
        require(path.is_file() and not path.is_symlink()
                and hashlib.sha256(path.read_bytes()).hexdigest() == digest, "recipe identity changed")
    body = render_campaign(bundle/"enterprise_oci_campaign.sh",
                           admission["recipes"]["enterprise_oci_campaign.sh"])
    return body
