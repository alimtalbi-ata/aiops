"""Independent offline multi-viewport evidence audit; no runtime qualification."""
import argparse
import hashlib
import io
import json
import zipfile
from pathlib import Path
from PIL import Image
from audit_installed_operator import audit, require

SIZES = ((1600, 1000), (1366, 768), (1920, 1080))
GROUPS = ("views", "recurrence_views", "operator_views")


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def unique_json(raw):
    def pairs(items):
        result = {}
        for key, value in items:
            require(key not in result, "duplicate JSON key: " + key)
            result[key] = value
        return result
    return json.loads(raw, object_pairs_hook=pairs)


def semantic(value):
    if isinstance(value, dict):
        return {k: semantic(v) for k, v in value.items()
                if k not in ("viewport", "screenshot_sha256")}
    if isinstance(value, list):
        return [semantic(v) for v in value]
    return value


def check_desktop(z, campaign, release, primary, source):
    rows = campaign["gamma_desktop_viewports"]
    require(rows == release["gamma_desktop_viewports"] and len(rows) == 3,
            "release viewport binding")
    indexed = {}
    for row in rows:
        vp = row["viewport"]
        size = (vp["width"], vp["height"])
        require(size in SIZES and size not in indexed, "viewport inventory")
        require(row["screenshots"] == 27 and row["operator_views"] == 9
                and row["same_semantic_projection"] is True, "viewport counts")
        indexed[size] = row
    hashes = set()
    counts = {}
    for width, height in SIZES:
        label = f"{width}x{height}"
        stem = "capacity-oci-browser" + ("" if (width, height) == SIZES[0] else "-" + label)
        raw = z.read(stem + ".json")
        report = unique_json(raw)
        row = indexed[(width, height)]
        require(sha(raw) == row["report_sha256"], "report hash " + label)
        require(report["source_sha"] == source and report["viewport"] == {"width": width, "height": height},
                "report identity " + label)
        require(semantic(report) == semantic(primary), "semantic projection " + label)
        require(report["production_authorized"] is False and report["read_only_network"] is True
                and report["inference_performed"] is False and report["target"] == "INSTALLED_OCI_GAMMA",
                "readback authority")
        require([len(report[k]) for k in GROUPS] == [15, 3, 9], "view counts")
        shots = [x for k in GROUPS for x in report[k]]
        names = [x["screenshot"] for x in shots]
        require(len(set(names)) == 27 and all(Path(n).name == n and n.endswith(".png") for n in names),
                "screenshot names")
        require({n for n in z.namelist() if n.startswith(stem + "/") and n.endswith(".png")}
                == {stem + "/" + n for n in names}, "archive screenshot inventory")
        for shot in shots:
            data = z.read(stem + "/" + shot["screenshot"])
            h = sha(data)
            require(h == shot["screenshot_sha256"] and h not in hashes, "screenshot digest")
            hashes.add(h)
            with Image.open(io.BytesIO(data)) as image:
                require(image.format == "PNG" and image.size == (width, height), "screenshot dimensions")
                image.load()
        counts[label] = len(shots)
    require(len(hashes) == 81, "total screenshot inventory")
    return counts


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("archive", type=Path)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--source-sha", required=True)
    args = parser.parse_args()
    require(sha(args.archive.read_bytes()) == args.sha256, "archive digest")
    with zipfile.ZipFile(args.archive) as z:
        require(z.testzip() is None and len(z.namelist()) == len(set(z.namelist())), "ZIP integrity")
        names = ("capacity-oci-real-ai.json", "capacity-oci-real-ai-readback.json",
                 "capacity-oci-browser.json", "capacity-oci-campaign.json", "lab-release-status.json")
        a, b, g, c, l = [unique_json(z.read(n)) for n in names]
        require(a["source_sha"] == args.source_sha, "source SHA")
        require(l["capacity_campaign_sha256"] == sha(z.read(names[3])), "campaign hash")
        require(c["readback_inference_performed"] is False and c["readback_workflow_submissions"] == 0,
                "campaign readback authority")
        metrics = audit(a, b, g, c, l)
        counts = check_desktop(z, c, l, g, args.source_sha)
    print(json.dumps({"classification": "OFFLINE_INSTALLED_DESKTOP_AUDIT_ONLY",
                      "source_sha": args.source_sha, "screenshots": sum(counts.values()),
                      "operator_views": 27, "dimensions": counts, "production_authorized": False,
                      "causality_established": False, **metrics}, sort_keys=True))


if __name__ == "__main__":
    main()
