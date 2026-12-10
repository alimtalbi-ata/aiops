"""Measure compressed OCI blob costs from the verified retained inventory."""
import argparse
import hashlib
import json
from pathlib import Path
from oci_transport import read_bom, verify, parse, require
from full_enterprise_producer_pins import read_json, RETAINED_NAMED_PINS_SHA256
from assemble import SERVICES

GROUPS = {
    "core": set(SERVICES),
    "observability": {"grafana", "prometheus", "alertmanager", "temporal-ui"},
    "business": {"glpi", "glpi-db", "n8n", "n8n-intake", "mattermost",
                 "mattermost-db", "mattermost-callback"},
    "lab_qa": {"e17-target", "capacity-client", "enterprise-owner", "enterprise-browser"},
}

def measure(root, expected):
    receipt = verify(root, expected)
    bom = read_bom((root / "image-bom.json").read_bytes())
    require(set().union(*GROUPS.values()) == set(bom["images"])
            and sum(map(len, GROUPS.values())) == len(bom["images"]), "profile closure")
    store = root / "blobs"
    per_image = {}
    for name, row in bom["images"].items():
        md = row["manifest_digest"]
        manifest = parse((store / md[7:]).read_bytes())
        per_image[name] = {md, manifest["config"]["digest"],
                           *(layer["digest"] for layer in manifest["layers"])}
    def size(digests):
        return sum((store / digest[7:]).stat().st_size for digest in digests)
    all_blobs = set().union(*per_image.values())
    require(size(all_blobs) == receipt["bytes"], "inventory size mismatch")
    profiles = {key: set().union(*(per_image[name] for name in names))
                for key, names in GROUPS.items()}
    cumulative = set()
    rows = {}
    for key, digests in profiles.items():
        others = set().union(*(v for k, v in profiles.items() if k != key))
        rows[key] = {"images": len(GROUPS[key]), "standalone_blob_bytes": size(digests),
                     "incremental_blob_bytes": size(digests - cumulative),
                     "exclusive_blob_bytes": size(digests - others)}
        cumulative |= digests
    return {"classification": "V3_OCI_SIZE_ANALYSIS_ONLY",
            "source_sha": bom["source_sha"], "bom_sha256": expected,
            "unique_blob_bytes": size(all_blobs),
            "sum_image_blob_bytes": sum(size(d) for d in per_image.values()),
            "shared_bytes_saved": sum(size(d) for d in per_image.values()) - size(all_blobs),
            "profiles": rows,
            "images": {name: {"blob_bytes": size(digests)} for name, digests in
                       sorted(per_image.items(), key=lambda pair: -size(pair[1]))},
            "excludes_tar_zip_overhead": True, "production_authorized": False}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("content", type=Path)
    args = parser.parse_args()
    pins = read_json(Path(__file__).resolve().parents[3] /
                     ".github/lab-pins/e17-named-ab91c2c9.json")
    canonical = json.dumps(pins, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    require(hashlib.sha256(canonical.encode()).hexdigest() == RETAINED_NAMED_PINS_SHA256,
            "unreviewed delivery pins")
    print(json.dumps(measure(args.content, pins["bom_sha256"]), sort_keys=True, indent=2))

if __name__ == "__main__":
    main()
