"""Validate signed Storage image identities with either Docker image store.

Call only after the external key has authenticated the complete archive.
A config ID and its associated single-platform OCI manifest ID are both valid;
a foreign digest, tag, platform or ordered layer identity is not.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tarfile

TAGS = {"aiops-demo-lab/" + x + ":local" for x in
        ("san-sim", "storage-mock-api", "storage-observer")}
DIGEST = re.compile(r"sha256:[a-f0-9]{64}")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(raw):
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def read_expected(archive_path, ids_path):
    signed = {}
    for line in Path(ids_path).read_text().splitlines():
        identity, tag = line.split()
        require(tag in TAGS and tag not in signed and DIGEST.fullmatch(identity),
                "invalid signed Storage image identity")
        signed[tag] = identity
    require(set(signed) == TAGS, "incomplete signed Storage image identities")
    result = {}
    with tarfile.open(archive_path, "r:") as archive:
        def read(name):
            matches = [m for m in archive.getmembers() if m.name == name]
            require(len(matches) == 1 and matches[0].isfile()
                    and matches[0].size <= 4 * 1024 * 1024, "invalid OCI metadata member")
            return archive.extractfile(matches[0]).read()

        def descriptor(item):
            identity, size = item["digest"], item["size"]
            require(DIGEST.fullmatch(identity), "invalid OCI descriptor digest")
            raw = read("blobs/" + identity.replace(":", "/"))
            require(len(raw) == size and digest(raw) == identity, "OCI metadata digest mismatch")
            return json.loads(raw)

        index = json.loads(read("index.json"))
        for item in index["manifests"]:
            tag = item["annotations"]["io.containerd.image.name"].removeprefix("docker.io/")
            require(tag in signed and tag not in result, "unexpected OCI image tag")
            manifest = descriptor(item)
            require(manifest["mediaType"] == "application/vnd.oci.image.manifest.v1+json",
                    "expected single-platform OCI manifest")
            config = descriptor(manifest["config"])
            config_id = manifest["config"]["digest"]
            manifest_id = item["digest"]
            require(signed[tag] in (config_id, manifest_id), "signed image identity mismatch")
            layers = config["rootfs"]["diff_ids"]
            require(len(layers) == len(manifest["layers"]) and all(DIGEST.fullmatch(x) for x in layers),
                    "invalid signed layer identities")
            result[tag] = {"ids": {config_id, manifest_id}, "layers": layers,
                           "platform": (config["os"], config["architecture"])}
    require(set(result) == TAGS, "incomplete OCI image index")
    return result


def verify_engine(expected, *, allow_missing, runner=subprocess.run):
    listing = runner(["docker", "image", "ls", "--format", "{{.Repository}}:{{.Tag}}"],
                     check=True, capture_output=True, text=True)
    present = {tag.removeprefix("docker.io/") for tag in listing.stdout.splitlines()}
    for tag, identity in sorted(expected.items()):
        if allow_missing and tag not in present:
            continue
        row = runner(["docker", "image", "inspect", tag],
                     check=True, capture_output=True, text=True)
        items = json.loads(row.stdout)
        require(len(items) == 1, "unexpected engine image count")
        image = items[0]
        tags = {t.removeprefix("docker.io/") for t in image.get("RepoTags", [])}
        require(tag in tags and image["Id"] in identity["ids"]
                and image["RootFS"]["Layers"] == identity["layers"]
                and (image["Os"], image["Architecture"]) == identity["platform"],
                "Conflicting addon image: " + tag)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("before", "after"))
    args = parser.parse_args()
    expected = read_expected("images.tar", "image-ids.txt")
    verify_engine(expected, allow_missing=args.phase == "before")


if __name__ == "__main__":
    main()
