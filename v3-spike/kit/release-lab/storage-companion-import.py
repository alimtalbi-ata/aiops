#!/usr/bin/env python3
"""Import the separate Storage LAB archive; no service startup or production admission."""
import argparse
import hashlib
import json
import pathlib
import re
import subprocess
import tarfile

NAMES = {"san-sim", "storage-mock-api", "storage-observer", "nfs-lab",
         "smb-lab", "nas-probe", "smb-capacity", "storage-capacity-client"}

def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()

def validate(directory, source, expected_manifest):
    manifest = directory / "manifest.json"
    archive = directory / "storage-images.tar"
    if not re.fullmatch(r"[0-9a-f]{40}", source):
        raise ValueError("invalid pinned source")
    if not re.fullmatch(r"[0-9a-f]{64}", expected_manifest):
        raise ValueError("invalid pinned manifest digest")
    if digest(manifest) != expected_manifest:
        raise ValueError("manifest digest mismatch")
    data = json.loads(manifest.read_text())
    if (data.get("classification") != "STORAGE_LAB_DOCKER_ARCHIVE_BUILD_ONLY"
            or data.get("source_sha") != source
            or data.get("runtime_qualified") is not False
            or data.get("production_authorized") is not False):
        raise ValueError("invalid scope or source")
    images = data["images"]
    expected = {"aiops-storage/" + name + ":" + source for name in NAMES}
    if set(images) != expected or not all(
        re.fullmatch(r"sha256:[0-9a-f]{64}", value) for value in images.values()
    ):
        raise ValueError("unexpected image inventory")
    if digest(archive) != data["archive_sha256"]:
        raise ValueError("archive digest mismatch")
    return archive, archive_identities(archive, images)

def archive_identities(archive, images):
    """Bind the producer config IDs to the exact OCI descriptors in the archive."""
    def read_json(tar, name):
        member = tar.getmember(name)
        if not member.isfile() or member.size > 4 * 1024 * 1024:
            raise ValueError("invalid archive metadata: " + name)
        return tar.extractfile(member).read()
    def sha(raw):
        return "sha256:" + hashlib.sha256(raw).hexdigest()
    def blob(tar, descriptor):
        expected = descriptor["digest"]
        if not re.fullmatch(r"sha256:[0-9a-f]{64}", expected):
            raise ValueError("invalid OCI descriptor")
        raw = read_json(tar, "blobs/sha256/" + expected[7:])
        if sha(raw) != expected or len(raw) != descriptor["size"]:
            raise ValueError("OCI descriptor mismatch")
        return json.loads(raw)
    result = {}
    with tarfile.open(archive, "r:") as tar:
        config_by_tag = {}
        for entry in json.loads(read_json(tar, "manifest.json")):
            tags = entry["RepoTags"]
            if len(tags) != 1 or tags[0] in config_by_tag or tags[0] not in images:
                raise ValueError("unexpected archive tags")
            tag = tags[0]
            raw = read_json(tar, entry["Config"])
            if sha(raw) != images[tag]:
                raise ValueError("archive config digest mismatch: " + tag)
            config_by_tag[tag] = json.loads(raw)
        if set(config_by_tag) != set(images):
            raise ValueError("incomplete config inventory")
        for descriptor in json.loads(read_json(tar, "index.json"))["manifests"]:
            tag = descriptor["annotations"]["io.containerd.image.name"]
            if tag.startswith("docker.io/"):
                tag = tag[len("docker.io/"):]
            if tag not in images or tag in result:
                raise ValueError("unexpected OCI image name")
            if descriptor["mediaType"] != "application/vnd.oci.image.manifest.v1+json":
                raise ValueError("unexpected OCI manifest type")
            manifest = blob(tar, descriptor)
            if manifest["config"]["digest"] != images[tag]:
                raise ValueError("OCI config binding mismatch")
            config = blob(tar, manifest["config"])
            if config != config_by_tag[tag]:
                raise ValueError("OCI config content mismatch")
            layers = config["rootfs"]["diff_ids"]
            if not layers or len(layers) != len(manifest["layers"]) or not all(
                re.fullmatch(r"sha256:[0-9a-f]{64}", x) for x in layers
            ):
                raise ValueError("invalid layer inventory")
            if config["architecture"] != "amd64" or config["os"] != "linux" or config["config"]["User"] != "1000:1000":
                raise ValueError("invalid archived platform or user")
            result[tag] = {"config_id": images[tag], "manifest_id": descriptor["digest"], "layers": layers}
    if set(result) != set(images):
        raise ValueError("incomplete OCI inventory")
    return result

def verify_loaded(tag, expected):
    row, = json.loads(docker("image", "inspect", tag))
    actual = row["Id"]
    if (actual not in (expected["config_id"], expected["manifest_id"])
            or row["Config"]["User"] != "1000:1000"
            or row["Architecture"] != "amd64" or row["Os"] != "linux"
            or row["RootFS"]["Layers"] != expected["layers"]):
        raise ValueError("image mismatch: " + tag + " actual_id=" + actual
                         + " expected_config=" + expected["config_id"]
                         + " expected_manifest=" + expected["manifest_id"]
                         + " user=" + str(row["Config"]["User"])
                         + " architecture=" + str(row["Architecture"])
                         + " os=" + str(row["Os"])
                         + " layers_match=" + str(row["RootFS"]["Layers"] == expected["layers"]))
    return actual

def docker(*args):
    return subprocess.check_output(["docker", *args], text=True)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=pathlib.Path)
    parser.add_argument("--source", required=True)
    parser.add_argument("--manifest-sha256", required=True)
    parser.add_argument("--authorized-lab", action="store_true", required=True)
    parser.add_argument("--import-images", action="store_true")
    args = parser.parse_args()
    archive, images = validate(args.directory, args.source, args.manifest_sha256)
    if args.import_images:
        # Refuse replacing an existing source-qualified tag with different bytes.
        existing = {row["Repository"] + ":" + row["Tag"]
                    for row in map(json.loads, docker("image", "ls", "--format", "{{json .}}").splitlines())}
        for tag, expected in images.items():
            if tag in existing:
                verify_loaded(tag, expected)
        docker("load", "--input", str(archive))
        for tag, expected in images.items():
            verify_loaded(tag, expected)
    print(json.dumps({"source_sha": args.source, "validated_images": len(images),
                      "images_imported": args.import_images, "services_started": False,
                      "production_authorized": False, "signature_verified": False}))

if __name__ == "__main__":
    main()
