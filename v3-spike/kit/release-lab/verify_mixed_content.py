"""Read-only admission precheck for unsigned mixed-provenance OCI content.

The expected archive digest must be obtained independently. A successful check
does not authenticate a signature, authorize installation or change the V3 receiver.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import tarfile

from oci_transport import FULL_ENTERPRISE_SERVICES, MAX_BLOB, MAX_TOTAL, parse, require, valid_digest, walk
from oci_envelope import open_regular, sha_file, MAX_ARCHIVE, MAX_MEMBERS

PROPOSAL = "sha256:bc98fa236c3effb71245e4063aa525d34ff1fb7ba5e56711cd996339879df3e7"


def check_member(n, name, limit):
    require(n is not None and n.name == name and n.type == tarfile.REGTYPE
            and not n.pax_headers and not n.sparse and not n.linkname
            and 0 < n.size <= limit, "invalid archive member")


def verify(archive, expected_archive):
    require(valid_digest(expected_archive), "independent archive digest required")
    with open_regular(archive) as f:
        require(0 < os.fstat(f.fileno()).st_size <= MAX_ARCHIVE, "archive size invalid")
        require(sha_file(f) == expected_archive, "archive digest mismatch")
        with tarfile.open(fileobj=f, mode="r:") as t:
            first = t.next()
            check_member(first, "inventory-proposal.json", 1024**2)
            with t.extractfile(first) as inp:
                raw = inp.read()
            require("sha256:" + hashlib.sha256(raw).hexdigest() == PROPOSAL, "foreign proposal")
            p = parse(raw)
            require(p["classification"] == "UNSIGNED_MIXED_PROVENANCE_LAB_INVENTORY"
                    and p["production_authorized"] is False and p["distribution_authorized"] is False
                    and p["successor_signed"] is False and set(p["images"]) == FULL_ENTERPRISE_SERVICES
                    and p["changed_roles"] == ["gamma"]
                    and p["unchanged_roles"] == sorted(FULL_ENTERPRISE_SERVICES - {"gamma"}),
                    "wrong proposal scope")
            members = {}
            total = 0
            previous = ""
            for n in t:
                # TarFile iteration may yield the already-read first member; skip
                # only that exact object, never a repeated header later in the TAR.
                if n is first:
                    continue
                require(re.fullmatch(r"blobs/[a-f0-9]{64}", n.name) is not None
                        and n.name > previous and len(members) < MAX_MEMBERS-1,
                        "unexpected, duplicate or unordered blob")
                check_member(n, n.name, MAX_BLOB)
                previous = n.name
                value = "sha256:" + n.name[6:]
                total += n.size
                require(total <= MAX_TOTAL, "content exceeds bound")
                with t.extractfile(n) as inp:
                    require("sha256:" + hashlib.file_digest(inp, "sha256").hexdigest() == value,
                            "blob digest mismatch")
                members[value] = n

            def get(role, kind, value, size):
                require(value in members, "missing referenced blob " + role)
                n = members[value]
                require(size is None or size == n.size, "descriptor size mismatch")
                if kind == "blobs":
                    return None, n.size
                require(n.size <= (1024**2 if kind == "manifests" else 4*1024**2),
                        "metadata exceeds bound")
                with t.extractfile(n) as inp:
                    data = inp.read()
                require("sha256:" + hashlib.sha256(data).hexdigest() == value,
                        "metadata digest mismatch")
                return data, n.size

            seen = walk({"images": p["images"]}, get)
            require(set(seen) == set(members), "unreferenced blob inventory")
        require(sha_file(f) == expected_archive, "archive changed during verification")
    return dict(schema="aiops.oci.mixed-content-receiver-check.v1", result="CONTENT_BYTES_VERIFIED",
                archive_sha256=expected_archive, inventory_proposal_sha256=PROPOSAL,
                images=24, reused_roles=23, changed_roles=["gamma"], blobs=len(seen),
                content_bytes=total, full_content_verified=True, signature_verified=False,
                provenance_verified=False, runtime_qualified=False, distribution_authorized=False,
                production_authorized=False, enterprise_l4="HOLD")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive", type=Path)
    p.add_argument("--expected-archive-sha", required=True)
    a = p.parse_args()
    print(json.dumps(verify(a.archive, a.expected_archive_sha), sort_keys=True))
