"""Prepare the exact f4c710de support tree from original producer/receiver evidence.

This is a no-network, no-container preflight. It emits no historical runtime
receipt and grants no permission to run a campaign or perform a change.
"""
import argparse
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import zipfile

SOURCE = "f4c710de13d132ea7e90ed1cd127329d7b3984ba"
PRODUCER = (5508392, "a1c6240c101f076aecee84252293c26703244d9d1c29d7bc4d0077a946b86303")
RECEIVER = (9707, "a399c201252171bf2367a533a8a397d8caa608d12806f4631e268575c373ef94")
SUPPORT = "sha256:2c282969e6ae6b0a40244d79bf90da40831d8f42330e869f966e419e3948c343"
STAGER = "sha256:a9488ec09fafcb31ccf212b203b3c96ce4e06d3ab0b806a03d6c7b013c29b8a3"
STAGER_PATH = "v3-spike/kit/release-lab/runtime_payload.py"
APPLIANCES = {"capacity-client", "e17-target", "enterprise-browser", "enterprise-owner"}
SERVICES = {"alertmanager", "core", "evidence", "gamma", "grafana", "policy",
            "postgres", "prometheus", "temporal", "temporal-postgres", "temporal-ui",
            "twin", "worker"}


def require(ok, label):
    if not ok:
        raise ValueError(label)


def sha(data):
    return "sha256:" + hashlib.sha256(data).hexdigest()


def archive(path, identity):
    size, digest = identity
    require(path.is_file() and not path.is_symlink() and path.stat().st_size == size,
            "original ZIP size or path")
    with path.open("rb") as f:
        data = f.read(size + 1)
    require(len(data) == size and sha(data) == "sha256:" + digest, "original ZIP SHA-256")
    z = zipfile.ZipFile(io.BytesIO(data))
    names = z.namelist()
    require(len(names) == len(set(names)) and z.testzip() is None, "original ZIP closure/CRC")
    return z


def bind(producer, receiver):
    def read(z, member):
        return json.loads(z.read(member))

    auth = read(producer, "proof/auth/manifest.json")
    bom = read(producer, "proof/image-bom.json")
    support = producer.read("bundle/console-distribution-manifest.json")
    index = json.loads(support)
    r = read(receiver, "receipt.json")
    sig = read(receiver, "signature.json")
    require(sig["statement"] == auth and sig["result"] == r["result"] == "PASS",
            "signed statement/readback mismatch")
    require(auth["support_manifest_sha256"] == sha(support)
            and index["source_sha"] == index["producer_checkout_sha"] == SOURCE,
            "signed support manifest mismatch")
    require(r["classification"] == "V3_ENTERPRISE_CONSOLE_COLD_RECEIVER"
            and r["producer_run"] == 47588279809
            and r["source_sha"] == r["producer_checkout_sha"] == bom["source_sha"] == SOURCE
            and r["producer_daemon"] != r["receiver_daemon"]
            and r["bom_sha256"] == auth["bom_sha256"] == sha(producer.read("proof/image-bom.json"))
            and r["archive_sha256"] == auth["archive_sha256"]
            and (r["images"], r["containers"], r["scrape_targets"], r["metric_comparisons"]) == (17, 13, 5, 8)
            and set(r["appliance_images_verified"]) == APPLIANCES,
            "exact cold receiver tuple mismatch")
    require(all(r[k] is False for k in ("production_authorized", "business_campaign_executed",
                "appliance_campaign_executed", "product_build", "product_source_checkout")),
            "receiver scope mismatch")
    images = bom["images"]
    cold = read(receiver, "cold-images.json")
    containers = read(receiver, "containers.json")
    require(set(images) == set(cold) == SERVICES | APPLIANCES and set(containers) == SERVICES,
            "roles mismatch")
    for role, image in images.items():
        require(all(cold[role][k] == image[k] for k in ("reference", "config_digest", "engine_image_id")),
                "cold image mismatch: " + role)
        if role in SERVICES:
            require(containers[role]["image_id"] == image["engine_image_id"],
                    "running image mismatch: " + role)
    return r


def run(producer_zip, receiver_zip, source, output):
    with archive(producer_zip, PRODUCER) as p, archive(receiver_zip, RECEIVER) as r:
        receipt = bind(p, r)
    source, output = source.absolute(), output.absolute()
    stager = source / STAGER_PATH
    require(stager.resolve() == stager and sha(stager.read_bytes()) == STAGER, "native stager SHA-256")
    call = [sys.executable, "-I", str(stager)]
    subprocess.run(call + ["stage", str(source), str(output), SOURCE], check=True, capture_output=True)
    try:
        verify = subprocess.run(call + ["verify", str(output), SUPPORT, SOURCE],
                                check=True, capture_output=True, text=True)
    except subprocess.CalledProcessError:
        # Keep the new directory for inspection, never grant it a handoff result.
        raise ValueError("staged support differs from exact f4c710de inventory") from None
    return {"classification": "V3_CONSOLE_BUSINESS_SUPPORT_PREFLIGHT",
            "result": "SUPPORT_STAGED_AND_VERIFIED", "source_sha": SOURCE,
            "receiver_run": 47624474833, "receiver_artifact": 15976274282,
            "receiver_bom_sha256": receipt["bom_sha256"], "support": json.loads(verify.stdout),
            "legacy_receipt_emitted": False, "business_campaign_executed": False,
            "production_authorized": False}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("producer_zip", "receiver_zip", "exact_source", "new_support_dir"):
        cli.add_argument(name, type=Path)
    a = cli.parse_args()
    try:
        print(json.dumps(run(a.producer_zip, a.receiver_zip, a.exact_source, a.new_support_dir), sort_keys=True))
    except (ValueError, KeyError, OSError, zipfile.BadZipFile, subprocess.CalledProcessError) as exc:
        cli.exit(2, f"preflight refused: {exc}\n")
