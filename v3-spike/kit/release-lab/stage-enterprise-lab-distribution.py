"""Stage exact original LAB distribution ZIPs from the retained transport.

This is an offline package admission step, not an installer or runtime proof.
No inner ZIP is extracted, no image is loaded and no business action is invoked.
"""
import argparse
import hashlib
import json
import os
import pathlib
import re
import shutil
import stat
import tempfile
import zipfile

RETAINED_SHA = "ab06425ededa482ed8bb35203543fe116a88808c1ad2d5112381c7292f2efcef"
RETAINED_SIZE = 3571890017
CATALOG_BLOB = "23b506aba62d71e964dc3094e53d93ea52e4ce91"
ORIGINAL_CATALOG_BLOB = "3f52b9e05e2babc079807b1850cc9caebd8c2d97"
LABELS = {"enterprise-oci", "enterprise-auth", "enterprise-proof", "native-images",
          "native-support", "native-startup-proof", "n8n-images", "n8n-installed-proof"}


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def blob(raw):
    return hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()


def json_bytes(raw):
    def pairs(items):
        result = {}
        for k, v in items:
            require(k not in result, "duplicate JSON key")
            result[k] = v
        return result
    return json.loads(raw, object_pairs_hook=pairs)


def inspect_members(z, expected):
    infos = z.infolist()
    require(len(infos) == len(expected) and {i.filename for i in infos} == set(expected), "archive member closure")
    for i in infos:
        mode = i.external_attr >> 16
        require(not i.is_dir() and not stat.S_ISLNK(mode) and stat.S_IFMT(mode) in (0, stat.S_IFREG),
                "non-regular archive member")
        require(not i.flag_bits & 1 and i.file_size <= expected[i.filename], "encrypted or oversized member")


def stage(transport, catalog_path, output):
    require(transport.is_file() and not transport.is_symlink(), "transport regular file required")
    require(transport.stat().st_size == RETAINED_SIZE and digest(transport) == RETAINED_SHA, "retained transport identity")
    raw = catalog_path.read_bytes()
    require(blob(raw) == CATALOG_BLOB, "pinned catalog identity")
    catalog = json_bytes(raw)
    require(catalog["classification"] == "V3_ENTERPRISE_LAB_DISTRIBUTION_CATALOG_CANDIDATE"
            and catalog["production_authorized"] is False
            and catalog["unified_install_qualified"] is False, "LAB scope")
    retention = catalog["retention"]
    require(retention["artifact_id"] == 16111561544 and retention["size_bytes"] == RETAINED_SIZE
            and retention["sha256"] == "sha256:" + RETAINED_SHA and retention["workflow_result"] == "PASS", "retention identity")
    entries = catalog["artifacts"]
    require(set(entries) == LABELS, "original inventory")
    for label, item in entries.items():
        require(type(item["artifact_id"]) is int and type(item["size_bytes"]) is int and item["size_bytes"] > 0
                and re.fullmatch(r"sha256:[a-f0-9]{64}", item["sha256"]), "invalid pinned item")
    filenames = {f"{label}-{item['artifact_id']}.zip": item for label, item in entries.items()}
    require(len(filenames) == 8, "filename closure")
    expected = {name: item["size_bytes"] for name, item in filenames.items()}
    expected.update({"catalog.json": 65536, "retention-receipt.json": 65536})
    require(not output.exists() and not output.is_symlink() and output.parent.is_dir(), "new output directory required")
    require(shutil.disk_usage(output.parent).free > sum(expected.values()) + 64 * 1024**2, "insufficient staging space")
    tmp = pathlib.Path(tempfile.mkdtemp(prefix=".aiops-lab-stage-", dir=output.parent))
    try:
        with zipfile.ZipFile(transport) as z:
            inspect_members(z, expected)
            old_raw = z.read("catalog.json")
            old = json_bytes(old_raw)
            require(blob(old_raw) == ORIGINAL_CATALOG_BLOB and old["artifacts"] == entries, "retained catalog mismatch")
            r = json_bytes(z.read("retention-receipt.json"))
            require(r["classification"] == "V3_ENTERPRISE_LAB_RETAINED_ORIGINAL_BYTES_ONLY"
                    and r["result"] == "PASS" and r["production_authorized"] is False
                    and r["product_rebuilt"] is False and r["worker_replayed"] is False
                    and r["catalog_sha256"] == "sha256:" + hashlib.sha256(old_raw).hexdigest()
                    and r["total_bytes"] == sum(x["size_bytes"] for x in entries.values()), "retention receipt mismatch")
            records = {x["filename"]: x for x in r["originals"]}
            require(len(r["originals"]) == len(records) == 8 and set(records) == set(filenames), "receipt inventory")
            proof = []
            for name, item in sorted(filenames.items()):
                rec = records[name]
                require((rec["artifact_id"], rec["run_id"], rec["bytes"], rec["sha256"]) ==
                        (item["artifact_id"], item["run_id"], item["size_bytes"], item["sha256"]), "receipt item mismatch")
                dest = tmp / name
                h = hashlib.sha256()
                count = 0
                with z.open(name) as src, dest.open("xb") as dst:
                    while chunk := src.read(1024 * 1024):
                        count += len(chunk)
                        require(count <= item["size_bytes"], "member overflow")
                        h.update(chunk)
                        dst.write(chunk)
                require(count == item["size_bytes"] and "sha256:" + h.hexdigest() == item["sha256"], "original archive mismatch: " + name)
                proof.append({"file": name, "role": item["role"], "bytes": count, "sha256": item["sha256"]})
                print("PASS", name, count, flush=True)
        (tmp / "catalog.json").write_bytes(raw)
        receipt = {"classification": "V3_ENTERPRISE_LAB_OFFLINE_PACKAGE_STAGING_ONLY",
                   "result": "PASS", "retained_artifact_id": 16111561544,
                   "retained_sha256": "sha256:" + RETAINED_SHA,
                   "catalog_sha256": "sha256:" + hashlib.sha256(raw).hexdigest(),
                   "originals": proof, "distribution_count": 5, "evidence_count": 3,
                   "inner_signature_reverified": False, "images_loaded": False,
                   "unified_install_qualified": False, "business_campaign_executed": False,
                   "production_authorized": False}
        (tmp / "stage-receipt.json").write_text(json.dumps(receipt, sort_keys=True) + "\n")
        require(not output.exists() and not output.is_symlink(), "output already exists")
        tmp.rename(output)
    finally:
        if tmp.exists():
            shutil.rmtree(tmp)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("transport", type=pathlib.Path)
    parser.add_argument("catalog", type=pathlib.Path)
    parser.add_argument("output", type=pathlib.Path)
    args = parser.parse_args()
    stage(args.transport, args.catalog, args.output)
