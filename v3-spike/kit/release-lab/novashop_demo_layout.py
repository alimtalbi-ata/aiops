"""Prepare the authenticated NovaShop LAB archive for registry-free Demo import.

No daemon, registry, image load, Swarm, service, or Enterprise mutation occurs.
Original signed manifests are retained; Docker v2 descriptors are normalized
into derived OCI manifests without changing config or layer bytes.
"""
import argparse
import json
from pathlib import Path
import shutil

from distribution_manifest import canonical, read_regular, sha, write_new
from novashop_signed_distribution import authenticate
from oci_envelope import unpack
from oci_transport import read_bom, require, verify


DOCKER_TO_OCI = {
    "application/vnd.docker.distribution.manifest.v2+json": "application/vnd.oci.image.manifest.v1+json",
    "application/vnd.docker.container.image.v1+json": "application/vnd.oci.image.config.v1+json",
    "application/vnd.docker.image.rootfs.diff.tar.gzip": "application/vnd.oci.image.layer.v1.tar+gzip",
}


def native_manifest(raw):
    manifest = json.loads(raw)
    if manifest["mediaType"] == "application/vnd.oci.image.manifest.v1+json":
        return raw
    require(manifest["mediaType"] in DOCKER_TO_OCI, "unsupported source manifest")
    manifest["mediaType"] = DOCKER_TO_OCI[manifest["mediaType"]]
    for desc in [manifest["config"], *manifest["layers"]]:
        desc["mediaType"] = DOCKER_TO_OCI.get(desc["mediaType"], desc["mediaType"])
    require(manifest["config"]["mediaType"] == "application/vnd.oci.image.config.v1+json",
            "unsupported native config")
    require(all(x["mediaType"] in {
        "application/vnd.oci.image.layer.v1.tar",
        "application/vnd.oci.image.layer.v1.tar+gzip",
        "application/vnd.oci.image.layer.v1.tar+zstd",
    } for x in manifest["layers"]), "unsupported native layer")
    return canonical(manifest)


def prepare(bundle, root, source, producer, key_sha):
    doc = authenticate(bundle, key_sha, source, producer)
    bom_sha = doc["support_files"]["image-bom.json"]
    # New destination only; never remove a pre-existing directory on rejection.
    root.mkdir(mode=0o700)
    try:
        store = root / "store"
        unpack(bundle / "images.tar", store, doc["archive_sha256"], bom_sha,
               novashop=True)
        proof = verify(store, bom_sha, novashop=True)
        bom = read_bom(read_regular(store / "image-bom.json", 1024**2),
                       novashop=True)
        require(bom["source_sha"] == source, "unexpected source")
        layout = root / "oci"
        (layout / "blobs").mkdir(parents=True, mode=0o700)
        originals = root / "original-manifests"
        originals.mkdir(mode=0o700)
        manifests = []
        inventory = []
        for role, row in sorted(bom["images"].items()):
            digest = row["manifest_digest"]
            raw = read_regular(store / "blobs" / digest[7:], 1024**2)
            require(sha(raw) == digest, "manifest identity mismatch")
            write_new(originals / (role + ".json"), raw)
            native = native_manifest(raw)
            native_digest = sha(native)
            if native_digest != digest:
                target = store / "blobs" / native_digest[7:]
                if target.exists():
                    require(read_regular(target, 1024**2) == native, "derived blob collision")
                else:
                    write_new(target, native)
            manifest = json.loads(native)
            manifests.append({
                "mediaType": manifest["mediaType"],
                "digest": native_digest,
                "size": len(native),
                "platform": {"os": "linux", "architecture": "amd64"},
                "annotations": {"org.opencontainers.image.ref.name": role},
            })
            inventory.append({
                "role": role, "manifest_digest": digest,
                "native_manifest_digest": native_digest,
                "manifest_normalized": native_digest != digest,
                "config_digest": row["config_digest"],
                "producer_engine_image_id": row["engine_image_id"],
                "candidate_local_tag": "aiops-demo-lab/" + role + ":" + digest[7:],
            })
        # Move verified blob bytes within the fresh directory without duplicating
        # the potentially multi-gigabyte payload. Original and derived blobs are retained.
        (store / "blobs").rename(layout / "blobs" / "sha256")
        (store / "image-bom.json").rename(root / "image-bom.json")
        store.rmdir()
        write_new(layout / "oci-layout", canonical({"imageLayoutVersion": "1.0.0"}))
        index = canonical({"schemaVersion": 2,
                           "mediaType": "application/vnd.oci.image.index.v1+json",
                           "manifests": manifests})
        write_new(layout / "index.json", index)
        receipt = {
            "classification": "V3_DEMO_NOVASHOP_LAYOUT_PREPARED",
            "source_sha": source, "producer_daemon_id": producer,
            "trusted_public_key_sha256": key_sha,
            "archive_sha256": doc["archive_sha256"],
            "bom_sha256": bom_sha, "layout_index_sha256": sha(index),
            "images": inventory, "verified_blob_count": proof["blobs"],
            "signed_archive_verified": True,
            "registry_started": False, "docker_imported": False,
            "runtime_qualified": False, "enterprise_interop_qualified": False,
            "production_authorized": False,
        }
        write_new(root / "receipt.json", canonical(receipt))
        return receipt
    except BaseException:
        shutil.rmtree(root)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("new_root", type=Path)
    parser.add_argument("source")
    parser.add_argument("producer")
    parser.add_argument("trusted_key_sha")
    args = parser.parse_args()
    print(json.dumps(prepare(args.bundle, args.new_root, args.source,
                             args.producer, args.trusted_key_sha), sort_keys=True))


if __name__ == "__main__":
    main()
