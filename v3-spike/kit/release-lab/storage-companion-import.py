#!/usr/bin/env python3
"""Import the separate Storage LAB archive; no service startup or production admission."""
import argparse
import hashlib
import json
import pathlib
import re
import subprocess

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
    return archive, images

def docker(*args):
    return subprocess.check_output(["docker", *args], text=True)

def require_classic_store():
    """Compare config digests only on the qualified Docker image store."""
    try:
        rows = json.loads(docker("info", "--format", "{{json .DriverStatus}}"))
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        raise SystemExit("Cannot identify Docker image store; no image was loaded.") from exc
    if rows is None:
        rows = []
    if not isinstance(rows, list) or not all(
        isinstance(row, list) and len(row) == 2 and all(isinstance(v, str) for v in row)
        for row in rows
    ):
        raise SystemExit("Invalid Docker image-store report; no image was loaded.")
    if any("io.containerd.snapshotter.v1" in row for row in rows):
        raise SystemExit(
            "Storage LAB archive import currently requires a separate Docker daemon "
            "with the classic image store. Containerd was detected; no image was loaded."
        )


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
        require_classic_store()
        # Refuse replacing an existing source-qualified tag with different bytes.
        existing = {row["Repository"] + ":" + row["Tag"]
                    for row in map(json.loads, docker("image", "ls", "--format", "{{json .}}").splitlines())}
        for tag, expected in images.items():
            if tag in existing and docker("image", "inspect", "--format", "{{.Id}}", tag).strip() != expected:
                raise ValueError("existing tag conflict: " + tag)
        docker("load", "--input", str(archive))
        for tag, expected in images.items():
            row, = json.loads(docker("image", "inspect", tag))
            if (row["Id"] != expected or row["Config"]["User"] != "1000:1000"
                    or row["Architecture"] != "amd64" or row["Os"] != "linux"):
                raise ValueError("imported image mismatch: " + tag)
    print(json.dumps({"source_sha": args.source, "validated_images": len(images),
                      "images_imported": args.import_images, "services_started": False,
                      "production_authorized": False, "signature_verified": False}))

if __name__ == "__main__":
    main()
