"""Receiver-side campaign preflight; does not launch containers."""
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
    body = render_campaign(bundle/"enterprise_oci_campaign.sh",
                           admission["recipes"]["enterprise_oci_campaign.sh"])
    return body
