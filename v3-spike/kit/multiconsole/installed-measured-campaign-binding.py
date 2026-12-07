"""Read-only admission of a measured campaign on the actual cold-installed OCI runtime.

Call before Worker shutdown and campaign cleanup. A historical archive alone
cannot satisfy this boundary. The receiver supplies its independently checked
tuple; no inference, remediation, container mutation or production grant.
"""
import hashlib
import importlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

binding = importlib.import_module("same-runtime-measured-binding")
require = binding.require
ROOT = Path("/tmp/aiops-v3-rootless-ci")
PROJECT = "v3-enterprise-cold-runtime"
SERVICES = {"postgres", "core", "twin", "evidence", "policy",
            "temporal-postgres", "temporal", "worker"}


def docker(*args):
    return subprocess.check_output(["docker", *args], text=True, timeout=60).strip()


def private_json(path):
    require(path.is_file() and not path.is_symlink() and path.resolve() == path,
            "regular private receipt")
    st = path.stat()
    require(st.st_uid == os.getuid() and st.st_size <= 8388608,
            "bounded owned receipt")
    raw = path.read_bytes()
    require(0 < len(raw) <= 8388608, "receipt size")
    return json.loads(raw), "sha256:" + hashlib.sha256(raw).hexdigest()


def verify_services(bound, restart, image_inventory, inspected):
    """Pure check; inspected is obtained directly from Docker by main."""
    require(set(bound["service_ids"]) == set(inspected) == SERVICES,
            "complete service inventory")
    for service, cid in bound["service_ids"].items():
        row = inspected[service]
        image = image_inventory[service]
        labels = row["Config"]["Labels"]
        require(re.fullmatch(r"[a-f0-9]{64}", cid) and row["Id"] == cid
                and labels["com.docker.compose.project"] == PROJECT
                and labels["com.docker.compose.service"] == service
                and row["State"]["Running"] is True
                and row["State"]["Health"]["Status"] == "healthy"
                and row["State"]["StartedAt"] == restart["services"]["after"][service]["started_at"],
                "restarted service identity: " + service)
        require(row["Image"] == image["engine_image_id"]
                and row["Config"]["Image"] == image["reference"]
                and row["HostConfig"]["Privileged"] is False
                and not row["HostConfig"].get("PortBindings")
                and set(row["NetworkSettings"]["Networks"]) == {PROJECT + "_backend"},
                "installed service image and isolation: " + service)


def attest():
    e = os.environ
    require(e.get("GITHUB_ACTIONS") == "true"
            and e.get("RUNNER_ENVIRONMENT") == "github-hosted"
            and e.get("GITHUB_REF_NAME") in ("qa/v3-console-demo-projection-20261206",
                                           "v3-spike/po-shared-runtime-20261204")
            and os.getuid() != 0 and e.get("V3_ROOT") == str(ROOT)
            and e.get("V3_CONSOLE_BUSINESS") == "1"
            and e.get("V3_ENTERPRISE_CAMPAIGN_PROFILE") == "unified-two",
            "disposable installed Enterprise CI")
    state = ROOT / "enterprise-console-business"
    require(e["RUNNER_TEMP"] == str(state) and state.is_dir()
            and state.resolve() == state and state.stat().st_uid == os.getuid(),
            "private live campaign directory")
    require(e["DOCKER_HOST"] == "unix:///run/user/" + str(os.getuid()) + "/docker.sock"
            and docker("info", "--format", "{{.DockerRootDir}}") == str(ROOT / "docker-data")
            and "name=rootless" in docker("info", "--format", "{{json .SecurityOptions}}"),
            "isolated rootless daemon")
    cold, cold_sha = private_json(ROOT / "receiver-proof/receipt.json")
    product, qualifier = e["V3_PRODUCT_SOURCE_SHA"], e["GITHUB_SHA"]
    require(all(re.fullmatch(r"[a-f0-9]{40}", x) for x in (product, qualifier))
            and cold_sha == e["V3_EXPECTED_CONSOLE_RECEIPT"]
            and cold["classification"] == "V3_ENTERPRISE_CONSOLE_COLD_RECEIVER"
            and cold["result"] == "PASS"
            and cold["source_sha"] == product
            and cold["producer_checkout_sha"] == e["V3_EXPECTED_CONSOLE_PRODUCER"]
            and cold["producer_run"] == int(e["V3_EXPECTED_CONSOLE_RUN"])
            and cold["bom_sha256"] == e["EXPECTED_BOM_SHA"] == e["V3_EXPECTED_CONSOLE_BOM"]
            and cold["archive_sha256"] == e["V3_EXPECTED_CONSOLE_ARCHIVE"]
            and cold["receiver_daemon"] == e["V3_EXPECTED_CONSOLE_DAEMON"] == docker("info", "--format", "{{.ID}}")
            and cold["producer_daemon"] != cold["receiver_daemon"]
            and cold["images"] == 17 and cold["containers"] == 13
            and all(cold[k] is False for k in ("product_build", "product_source_checkout",
                                              "business_campaign_executed", "production_authorized")),
            "exact independently verified cold tuple")
    bundle = ROOT / "receiver-inbox/bundle"
    bom, bom_sha = private_json(bundle / "enterprise-console-bom.json")
    manifest, manifest_sha = private_json(bundle / "console-distribution-manifest.json")
    require(bom_sha == cold["bom_sha256"]
            and bom["classification"] == "DISPOSABLE_POC_ENTERPRISE_CONSOLE_IMAGE_BOM"
            and bom["source_sha"] == product and bom["production_authorized"] is False
            and manifest_sha == e["V3_EXPECTED_CONSOLE_SUPPORT"]
            and manifest["classification"] == "V3_ENTERPRISE_CONSOLE_BUNDLE_CONTENT"
            and manifest["source_sha"] == product
            and manifest["producer_checkout_sha"] == cold["producer_checkout_sha"]
            and manifest["production_authorized"] is False
            and manifest["files"]["enterprise-console-bom.json"] == bom_sha[7:],
            "signed support and BOM identity")
    images, _ = private_json(ROOT / "receiver-proof/cold-images.json")
    require(set(images) == set(bom["images"]) and len(images) == 17,
            "verified image closure")
    for name in SERVICES:
        row = images[name]
        expected = bom["images"][name]
        require(row["reference"] == expected["reference"]
                and row["config_digest"] == expected["config_digest"]
                and re.fullmatch(r"sha256:[a-f0-9]{64}", row["engine_image_id"]),
                "cold image identity: " + name)
    report, _ = private_json(state / "enterprise-worker-report.json")
    restart, _ = private_json(state / "enterprise-restart-report.json")
    bound = binding.project(report, restart, product)
    require(bound["campaign_profile"] == "unified-two", "two-case measured campaign")
    require(docker("network", "inspect", "--format", "{{.Internal}}", PROJECT + "_backend") == "true",
            "internal backend")
    inspected = {}
    for service, cid in bound["service_ids"].items():
        row, = json.loads(docker("inspect", cid))
        inspected[service] = row
    verify_services(bound, restart, images, inspected)
    for name in ("enterprise-proxy-target", "v3-enterprise-a", "v3-enterprise-c"):
        require(docker("inspect", "--format", "{{.State.Running}}", name) == "false",
                "owner and models stopped")
    result = {"classification": "V3_INSTALLED_MEASURED_CAMPAIGN_BINDING",
              "result": "PASS", "product_source_sha": product,
              "qualification_checkout_sha": qualifier,
              "campaign_profile": "unified-two", "compose_project": PROJECT,
              "receiver_daemon": cold["receiver_daemon"],
              "cold_receiver_receipt_sha256": cold_sha,
              "bom_sha256": bom_sha, "archive_sha256": cold["archive_sha256"],
              "support_manifest_sha256": manifest_sha,
              "binding_sha256": binding.digest(bound),
              "binding": bound, "runtime_attested_at_export": True,
              "console_integration_qualified": False,
              "production_authorized": False}
    return result


def main():
    result = attest()
    output = ROOT / "enterprise-console-business/enterprise-installed-measured-binding.json"
    with output.open("x") as f:
        json.dump(result, f, sort_keys=True, indent=2)
        f.write("\n")


if __name__ == "__main__":
    main()
