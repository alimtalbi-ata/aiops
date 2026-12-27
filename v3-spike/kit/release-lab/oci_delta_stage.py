"""Authenticated incremental staging into a LAB registry.

No service activation, tag replacement or production authority.
"""
import hashlib
import http.client
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from distribution_manifest import (
    read_regular, require, sha, write_new,
)
from oci_transport import MANIFESTS, read_bom, parse
from oci_import import location_path
from oci_delta_admission import admit
from oci_delta_signature import MAX_BOM, MAX_DELTA
from oci_delta_envelope import inspect_archive


STAGING_ROLES = frozenset({
    "enterprise-browser",
    "gamma",
})


def stage(*, port=15083, **admission):
    require(port == 15083, "dedicated LAB registry required")

    # Authenticate and stage the same private snapshot.
    with TemporaryDirectory(prefix="e34-stage-") as tmp:
        root = Path(tmp)
        args = dict(admission)

        for key, limit in (
            ("base_bom", MAX_BOM),
            ("partial_bom", MAX_BOM),
            ("archive", MAX_DELTA),
        ):
            data = read_regular(args[key], limit)
            path = root / key
            write_new(path, data)
            args[key] = path

        receipt = admit(**args)

        require(
            receipt["result"]
            == "AUTHENTICATED_DELTA_CONTENT_ONLY",
            "admission required",
        )

        base = read_bom(args["base_bom"].read_bytes())
        partial = json.loads(args["partial_bom"].read_bytes())

        require(
            len(receipt["replaced_roles"]) == 1
            and receipt["replaced_roles"][0] in STAGING_ROLES,
            "unsupported staging scope",
        )

        files = inspect_archive(
            args["archive"].read_bytes(),
            receipt["archive_sha256"],
        )

        role = receipt["replaced_roles"][0]

        if role == "enterprise-browser":
            return stage_browser(
                port, base, partial, files, receipt
            )

        return stage_component(
            port, base, partial, files, receipt,
            role=role
        )


def stage_browser(port, base, partial, files, receipt):
    return stage_component(
        port, base, partial, files, receipt,
        role="enterprise-browser"
    )


def stage_component(port, base, partial, files, receipt, *, role):
    require(port == 15083, "dedicated LAB registry required")
    require(role in STAGING_ROLES, "unsupported component")
    require(
        receipt["result"] == "AUTHENTICATED_DELTA_CONTENT_ONLY"
        and receipt["replaced_roles"] == [role]
        and receipt["signature_verified"] is True
        and receipt["base_signature_verified"] is True
        and receipt["content_verified"] is True
        and receipt["production_authorized"] is False
        and receipt["activated"] is False,
        "authenticated component admission required",
    )
    require(
        set(partial["images"]) == {role},
        "component scope mismatch",
    )
    prefix = "/v2/aiops-v3/" + role

    old = base["images"][role]["manifest_digest"]
    new = partial["images"][role]["manifest_digest"]

    accept = {"Accept": ", ".join(sorted(MANIFESTS))}

    def request(method, path, statuses,
                body=None, headers=None, check=None):
        conn = http.client.HTTPConnection(
            "127.0.0.1", port, timeout=60
        )
        try:
            conn.request(
                method, path,
                body=body, headers=headers or {},
            )
            response = conn.getresponse()

            require(
                response.status in statuses,
                f"{method}: unexpected status {response.status}",
            )

            if check:
                check(response)

            return response.status, response.getheaders()
        finally:
            conn.close()

    def verify_bytes(response, value, size=None):
        require(
            response.getheader("Docker-Content-Digest") == value,
            "registry digest header mismatch",
        )

        h = hashlib.sha256()
        total = 0
        limit = size if size is not None else 1024**2

        while chunk := response.read(1024**2):
            total += len(chunk)
            require(total <= limit, "oversize readback")
            h.update(chunk)

        require(
            size is None or total == size,
            "registry size mismatch",
        )
        require(
            "sha256:" + h.hexdigest() == value,
            "registry content mismatch",
        )

    def verify_manifest(value):
        request(
            "GET", prefix + "/manifests/" + value,
            {200}, headers=accept,
            check=lambda r: verify_bytes(r, value),
        )

    # Rollback manifest must exist before any mutation.
    verify_manifest(old)

    manifest_raw = files["blobs/" + new[7:]]
    require(sha(manifest_raw) == new, "manifest mismatch")

    manifest = parse(manifest_raw)

    descriptors = {
        d["digest"]: d["size"]
        for d in [manifest["config"], *manifest["layers"]]
    }

    uploaded = []
    reused = []

    # Validate all existing dependencies before uploading.
    missing = []

    for value, size in sorted(descriptors.items()):
        endpoint = prefix + "/blobs/" + value
        status, _ = request("HEAD", endpoint, {200, 404})

        if status == 404:
            require(
                "blobs/" + value[7:] in files,
                "missing original dependency",
            )
            missing.append(value)
        else:
            request(
                "GET", endpoint, {200},
                check=lambda r, v=value, s=size:
                    verify_bytes(r, v, s),
            )
            reused.append(value)

    for value in missing:
        data = files["blobs/" + value[7:]]

        _, headers = request(
            "POST", prefix + "/blobs/uploads/",
            {202}, body=b"",
            headers={"Content-Length": "0"},
        )

        locations = [
            v for k, v in headers
            if k.lower() == "location"
        ]
        require(len(locations) == 1, "invalid upload location")

        upload = location_path(
            locations[0], role, port, value
        )

        request(
            "PUT", upload, {201}, body=data,
            headers={
                "Content-Type": "application/octet-stream",
                "Content-Length": str(len(data)),
            },
            check=lambda r: require(
                r.getheader("Docker-Content-Digest") == value,
                "upload digest mismatch",
            ),
        )

        request(
            "GET", prefix + "/blobs/" + value, {200},
            check=lambda r: verify_bytes(r, value, len(data)),
        )

        uploaded.append(value)

    # Publish only by immutable digest, never by active tag.
    status, _ = request(
        "HEAD", prefix + "/manifests/" + new,
        {200, 404}, headers=accept,
    )

    published = status == 404

    if published:
        request(
            "PUT", prefix + "/manifests/" + new,
            {201}, body=manifest_raw,
            headers={"Content-Type": manifest["mediaType"]},
            check=lambda r: require(
                r.getheader("Docker-Content-Digest") == new,
                "published manifest mismatch",
            ),
        )

    verify_manifest(new)
    verify_manifest(old)

    return {
        **receipt,
        "result": "AUTHENTICATED_LAB_DELTA_STAGED",
        "registry": f"127.0.0.1:{port}",
        "previous_digest": old,
        "candidate_digest": new,
        "rollback_digest": old,
        "uploaded_blobs": uploaded,
        "reused_blobs": reused,
        "uploaded_blob_bytes": sum(
            len(files["blobs/" + v[7:]])
            for v in uploaded
        ),
        "manifest_published": published,
        "manifest_bytes_uploaded":
            len(manifest_raw) if published else 0,
        "rollback_manifest_available": True,
        "services_restarted": 0,
        "qualification_verified": False,
        "installation_authorized": False,
        "activated": False,
        "production_authorized": False,
    }


def main():
    import argparse

    parser = argparse.ArgumentParser(
        description="Stage an authenticated LAB OCI delta"
    )
    parser.add_argument("configuration", type=Path)
    options = parser.parse_args()

    config = parse(
        read_regular(options.configuration, 64 * 1024)
    )

    expected = {
        "base_manifest",
        "base_signature",
        "base_public",
        "base_trust",
        "base_source",
        "base_daemon",
        "expected_base_sha",
        "delta_manifest",
        "delta_signature",
        "delta_public",
        "delta_trust",
        "target_source",
        "base_bom",
        "partial_bom",
        "archive",
        "base_store",
    }

    require(
        isinstance(config, dict)
        and set(config) == expected,
        "invalid staging configuration",
    )

    require(
        all(
            isinstance(value, str) and value
            for value in config.values()
        ),
        "invalid configuration value",
    )

    print(json.dumps(
        stage(port=15083, **config),
        indent=2,
        sort_keys=True,
    ))


if __name__ == "__main__":
    main()
