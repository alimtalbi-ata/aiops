"""Bounded incremental OCI envelope verification.

No Docker mutation, installation or activation.
"""
import gzip
import io
import json
import re
import tarfile

from distribution_manifest import read_regular, require, sha
from oci_transport import read_bom, walk
from oci_partial import compose_partial
from oci_composite import canonical
from oci_delta import blob_reader

MAX_COMPRESSED = 64 * 1024**2
MAX_EXPANDED = 128 * 1024**2
MAX_METADATA = 1024**2
MAX_MEMBERS = 6196

METADATA = {
    "partial-bom.json",
    "composite-candidate.json",
    "receipt.json",
}


def inspect_archive(raw, expected_sha):
    require(
        0 < len(raw) <= MAX_COMPRESSED,
        "invalid archive size",
    )
    require(
        sha(raw) == expected_sha,
        "archive digest mismatch",
    )

    with gzip.GzipFile(fileobj=io.BytesIO(raw)) as gz:
        expanded = gz.read(MAX_EXPANDED + 1)

    require(
        len(expanded) <= MAX_EXPANDED,
        "expanded archive too large",
    )

    files = {}
    seen = set()

    with tarfile.open(
        fileobj=io.BytesIO(expanded),
        mode="r:",
    ) as tar:
        for member in tar:
            name = member.name

            require(
                name not in seen
                and len(seen) < MAX_MEMBERS,
                "duplicate or excessive members",
            )
            seen.add(name)

            require(
                not member.pax_headers
                and not member.sparse
                and not member.linkname,
                "unsupported archive member",
            )

            if name == "blobs" and member.isdir():
                require(member.size == 0, "invalid directory")
                continue

            require(
                member.type == tarfile.REGTYPE,
                "regular files required",
            )

            is_blob = re.fullmatch(
                r"blobs/[a-f0-9]{64}", name
            ) is not None

            require(
                name in METADATA or is_blob,
                "unexpected archive path",
            )

            limit = (
                MAX_METADATA
                if name in METADATA
                else MAX_EXPANDED
            )

            require(
                0 < member.size <= limit,
                "invalid member size",
            )

            with tar.extractfile(member) as stream:
                data = stream.read(member.size + 1)

            require(
                len(data) == member.size,
                "invalid member length",
            )

            if is_blob:
                require(
                    sha(data) == "sha256:" + name[6:],
                    "blob digest mismatch",
                )

            files[name] = data

    require(
        METADATA <= files.keys(),
        "missing metadata",
    )

    return files


def verify_content(
    base_raw, partial_raw, archive_raw,
    expected_archive_sha, base_store,
):
    files = inspect_archive(
        archive_raw, expected_archive_sha
    )

    require(
        files["partial-bom.json"] == partial_raw,
        "embedded partial BOM mismatch",
    )

    base = read_bom(base_raw)
    partial = json.loads(partial_raw)

    composite = compose_partial(
        base_raw, partial_raw
    )

    require(
        files["composite-candidate.json"]
        == canonical(composite),
        "embedded composite mismatch",
    )

    roles = set(partial["images"])

    old_inventory = walk(
        {
            "images": {
                role: base["images"][role]
                for role in sorted(roles)
            }
        },
        blob_reader([base_store]),
    )

    payload = {
        "sha256:" + name[6:]: data
        for name, data in files.items()
        if name.startswith("blobs/")
    }

    base_reader = blob_reader([base_store])

    def get(service, kind, value, size):
        if value in payload:
            data = payload[value]

            require(
                size is None or len(data) == size,
                "descriptor size mismatch",
            )

            return (
                None if kind == "layer" else data,
                len(data),
            )

        return base_reader(
            service, kind, value, size
        )

    target_inventory = walk(
        {"images": partial["images"]},
        get,
    )

    expected = (
        set(target_inventory)
        - set(old_inventory)
    )

    require(
        set(payload) == expected,
        "missing or unexpected delta blobs",
    )

    return {
        "result": "DELTA_CONTENT_VERIFIED_ONLY",
        "base_bom_sha256": sha(base_raw),
        "partial_bom_sha256": sha(partial_raw),
        "archive_sha256": expected_archive_sha,
        "replaced_roles": sorted(roles),
        "delta_blobs": len(payload),
        "delta_bytes": sum(
            len(data) for data in payload.values()
        ),
        "preserved_images":
            len(base["images"]) - len(roles),
        "content_verified": True,
        "signature_verified": False,
        "base_signature_verified": False,
        "qualification_verified": False,
        "installation_authorized": False,
        "activated": False,
        "production_authorized": False,
    }
