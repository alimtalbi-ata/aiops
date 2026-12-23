"""Derive candidate LAB transport pins from a reviewed producer metadata ZIP.

Does not execute archives or qualify OCI/runtime. The operator must independently
review the successful exact run; the cold receiver rechecks the full API run
record, both ZIPs, signed support and actual OCI content.
"""
import argparse
import hashlib
import json
import pathlib
import subprocess
import tempfile
import zipfile

from full_enterprise_producer_pins import (
    ARTIFACT_FIELDS, NAMES, REPOSITORY_ID, check_zip, expiry, matches,
    no_duplicates, positive, read_json, require, verify_keep_producer,
)
from datetime import datetime, timezone


def digest(data):
    return "sha256:" + hashlib.sha256(data).hexdigest()


def member(archive, name, maximum=1024 * 1024):
    info = archive.getinfo(name)
    require(not info.is_dir() and not info.flag_bits & 1 and
            0 < info.file_size <= maximum, "invalid signed metadata member")
    return archive.read(info)


def as_json(data):
    return json.loads(data, object_pairs_hook=no_duplicates)


def candidate(zip_path, listing, *, source, run, branch, reviewed_integration=False):
    require(matches(r"[a-f0-9]{40}", source) and positive(run)
            and ((branch == "lab/keep-gamma-oci-convergence-20261223"
            and (source, run) in {("cb7262abf9ae0e5eeeb2a723eb91507dfd2f6ee3",51362614485),("20c2b526ed80b3a1b4c021e9b311b355f913dc30",51385399652)})
            or (reviewed_integration is True and branch == "integration/v3-enterprise-keep-learn-20261223"
                and source not in {"cb7262abf9ae0e5eeeb2a723eb91507dfd2f6ee3","20c2b526ed80b3a1b4c021e9b311b355f913dc30"}
                and run not in {51362614485,51385399652})),
            "expected LAB producer identity")
    rows = listing["artifacts"]
    require(type(rows) is list and len(rows) == 2 and
            {r["name"] for r in rows} == set(NAMES)
            and listing.get("total_count", 2) == 2, "artifact inventory")
    records = {}
    for row in rows:
        record = {k: row[k] for k in ARTIFACT_FIELDS}
        require(positive(record["id"]) and positive(record["size_in_bytes"])
                and matches(r"sha256:[a-f0-9]{64}", record["digest"])
                and expiry(record["expires_at"]) > datetime.now(timezone.utc)
                and row["expired"] is False, "artifact metadata")
        parent = row["workflow_run"]
        require(parent["id"] == run and parent["repository_id"] == REPOSITORY_ID
                and parent["head_repository_id"] == REPOSITORY_ID
                and parent["head_branch"] == branch and parent["head_sha"] == source,
                "artifact origin")
        records[row["name"]] = record
    require(len({r["id"] for r in records.values()}) == 2, "distinct artifacts")
    check_zip(zip_path, records[NAMES[0]])
    with zipfile.ZipFile(zip_path) as z:
        infos = z.infolist()
        require(0 < len(infos) <= 5000 and
                len({i.filename for i in infos}) == len(infos), "ZIP duplicate or inventory")
        statement = member(z, "proof/auth/manifest.json")
        signature = member(z, "proof/auth/manifest.sig", 4096)
        public = member(z, "proof/auth/public.der", 4096)
        manifest = as_json(statement)
        receipt = as_json(member(z, "proof/receipt.json"))
        bom_bytes = member(z, "bundle/full-enterprise-bom.json")
        bom = as_json(bom_bytes)
        sbom_index = member(z, "proof/sbom/index.json")
        support = member(z, "bundle/console-distribution-manifest.json")
        require(manifest["support_manifest_sha256"] == digest(support), "support signature binding")
        inventory = as_json(support)["files"]
        names = ("keep_adapter.py","keep_demo_bridge.py","keep_owned_publication.py",
                     "keep_replay.py","event_store.py","event.schema.json","KEEP-ADAPTER.md",
                     "KEEP-PROVIDERS.md","KEEP-OCI-GATES.md")
        if run == 51385399652 or reviewed_integration:
            from keep_support_inventory import NAMES as expanded_names
            names = expanded_names
            require({k for k in inventory if k.startswith("keep-lab/")} == {"keep-lab/"+n for n in names}, "expanded support inventory")
            require({i.filename for i in infos if i.filename.startswith("bundle/keep-lab/") and not i.is_dir()} == {"bundle/keep-lab/"+n for n in names}, "expanded ZIP inventory")
        for name in names:
            path = "keep-lab/" + name
            require(inventory[path] == hashlib.sha256(member(z, "bundle/" + path)).hexdigest(),
                    "Keep support digest mismatch")
    with tempfile.TemporaryDirectory(prefix="v3-pin-review-") as tmp:
        base = pathlib.Path(tmp)
        for name, data in (("manifest.json", statement), ("manifest.sig", signature), ("public.der", public)):
            (base / name).write_bytes(data)
        verify = subprocess.run(
            ["openssl", "pkeyutl", "-verify", "-pubin", "-keyform", "DER",
             "-inkey", str(base / "public.der"), "-rawin", "-in", str(base / "manifest.json"),
             "-sigfile", str(base / "manifest.sig")],
            capture_output=True, timeout=15, check=False)
        require(verify.returncode == 0, "manifest signature invalid")
    key = digest(public)
    require(manifest["classification"] == "V3_FULL_ENTERPRISE_LAB_DISTRIBUTION"
            and manifest["source_sha"] == source and manifest["production_authorized"] is False
            and manifest["platform"] == "linux/amd64", "signed LAB manifest scope")
    require(receipt["classification"] == "V3_FULL_ENTERPRISE_SIGNED_PRODUCER_ONLY"
            and receipt["source_sha"] == receipt["producer_checkout_sha"] == source
            and receipt["result"] == "PASS" and receipt["images"] == 24
            and receipt["named_e17_schema"] is True and receipt["signature_scope"] == "EPHEMERAL_LAB"
            and receipt["production_authorized"] is False and receipt["runtime_qualified"] is False
            and receipt["cold_install_qualified"] is False, "producer receipt scope")
    require(receipt["public_key_sha256"] == key
            and manifest["bom_sha256"] == receipt["bom_sha256"] == digest(bom_bytes)
            and manifest["sbom_index_sha256"] == digest(sbom_index)
            and len(bom["images"]) == 24, "signed metadata binding")
    archive_digest = manifest["archive_sha256"]
    require(matches(r"sha256:[a-f0-9]{64}", archive_digest)
            and receipt["archive_sha256"] == archive_digest
            and archive_digest != records[NAMES[1]]["digest"], "inner TAR digest binding")
    daemon = manifest["producer_daemon_id"]
    require(matches(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}", daemon), "producer daemon")
    return dict(source_sha=source, producer_checkout_sha=source, public_der_sha256=key,
                producer_daemon_id=daemon, bom_sha256=manifest["bom_sha256"],
                content_tar_sha256=archive_digest, producer_run=run, artifacts=records)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("metadata_zip", type=pathlib.Path)
    parser.add_argument("artifact_listing", type=pathlib.Path)
    parser.add_argument("--run-record", required=True, type=pathlib.Path)
    parser.add_argument("--source", required=True)
    parser.add_argument("--run", required=True, type=int)
    parser.add_argument("--branch", required=True)
    parser.add_argument("--reviewed-integration", action="store_true", help="Explicitly reviewed integration producer; not runtime qualification")
    args = parser.parse_args()
    try:
        listing = read_json(args.artifact_listing)
        pins = candidate(args.metadata_zip, listing,
                         source=args.source, run=args.run, branch=args.branch,
                         reviewed_integration=args.reviewed_integration)
        if args.reviewed_integration:
            from full_enterprise_producer_pins import verify_expanded_keep_producer
            verify_expanded_keep_producer(pins, read_json(args.run_record), listing,
                reviewed_source=args.source, reviewed_run=args.run, reviewed_branch=args.branch)
        elif args.run == 51385399652:
            from full_enterprise_producer_pins import verify_expanded_keep_producer
            verify_expanded_keep_producer(pins, read_json(args.run_record), listing,
                reviewed_source="20c2b526ed80b3a1b4c021e9b311b355f913dc30", reviewed_run=51385399652)
        else:
            verify_keep_producer(pins, read_json(args.run_record), listing)
    except (OSError, ValueError, KeyError, TypeError, zipfile.BadZipFile, subprocess.TimeoutExpired):
        raise SystemExit("V3_LAB_CANDIDATE_PINS_REJECTED") from None
    print(json.dumps(pins, indent=2))


if __name__ == "__main__":
    main()
