"""Bind the 22 retained product evidence files to V2 provenance; offline only."""
import argparse
import hashlib
import json
from pathlib import Path
import stat
from zipfile import ZipFile

from product_preflight_v2_draft import audit, bounded
from product_topology_candidate import document, require, RUNTIME, QUALIFICATION

MAX_MEMBER = 8 * 1024**2
MAX_BUNDLE = 64 * 1024**2
FIELDS = {
    "registry_receipt_sha256": "registry/{role}.json",
    "spdx_sha256": "spdx/{role}.spdx.json",
}


def bind(bom, provenance, compose, source, compose_sha, namespace, bundle):
    report = audit(bom, provenance, compose, source, compose_sha, namespace)
    records = document(provenance)["records"]
    expected = {template.format(role=role): records[role][field]
                for role in RUNTIME | QUALIFICATION for field, template in FIELDS.items()}
    members = bundle.infolist()
    require(len(members) == len(expected) and {m.filename for m in members} == set(expected),
            "missing, duplicate or unreviewed evidence member")
    require(sum(m.file_size for m in members) <= MAX_BUNDLE, "oversized evidence bundle")
    checked = {}
    for member in sorted(members, key=lambda x: x.filename):
        kind = stat.S_IFMT(member.external_attr >> 16)
        require(member.orig_filename == member.filename and not member.is_dir() and not (member.flag_bits & 1) and
                kind in (0, stat.S_IFREG) and 0 < member.file_size <= MAX_MEMBER,
                "unsafe or oversized evidence member: " + member.filename)
        with bundle.open(member) as f:
            data = f.read(member.file_size + 1)
        require(len(data) == member.file_size, "evidence size mismatch: " + member.filename)
        actual = "sha256:" + hashlib.sha256(data).hexdigest()
        require(actual == expected[member.filename], "evidence digest mismatch: " + member.filename)
        checked[member.filename] = actual
    return dict(report, evidence_bytes_verified=True, evidence_file_count=len(checked), evidence_sha256=checked)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("bom", "provenance", "compose", "evidence"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--source", required=True)
    parser.add_argument("--compose-sha256", required=True)
    parser.add_argument("--registry-namespace", required=True)
    args = parser.parse_args()
    require(0 < args.evidence.stat().st_size <= MAX_BUNDLE, "missing or oversized evidence archive")
    with ZipFile(args.evidence) as bundle:
        print(json.dumps(bind(*(bounded(getattr(args, name)) for name in ("bom", "provenance", "compose")),
                              args.source, args.compose_sha256, args.registry_namespace, bundle), sort_keys=True))


if __name__ == "__main__":
    main()
