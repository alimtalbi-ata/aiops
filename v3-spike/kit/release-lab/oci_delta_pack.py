"""Unsigned differential transport. Admission must authenticate its digest."""
import json
import os
import tarfile
from oci_delta_inventory import inventory
from oci_envelope import open_regular, HashedReader, sha_file, member_identity, MAX_ARCHIVE
from oci_transport import require, digest

def pack_delta(baseline, target, archive, baseline_sha, target_sha):
    delta = inventory(baseline, target, baseline_sha, target_sha)
    raw = json.dumps(delta, sort_keys=True, separators=(",", ":")).encode()
    fd = os.open(archive, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    try:
        with os.fdopen(fd, "wb") as out, tarfile.open(fileobj=out, mode="w", format=tarfile.USTAR_FORMAT) as tar:
            import io
            info = tarfile.TarInfo("delta.json")
            info.size, info.mode, info.mtime = len(raw), 0o600, 0
            tar.addfile(info, io.BytesIO(raw))
            for name in ["image-bom.json"] + ["blobs/" + d[7:] for d in delta["added_blobs"]]:
                expected, limit = member_identity(name, target_sha)
                with open_regular(target / name) as f:
                    size = os.fstat(f.fileno()).st_size
                    require(0 < size <= limit, "invalid member size")
                    info = tarfile.TarInfo(name)
                    info.size, info.mode, info.mtime = size, 0o600, 0
                    reader = HashedReader(f)
                    tar.addfile(info, reader)
                    require(reader.digest() == expected and not f.read(1), "source changed")
        with open_regular(archive) as f:
            require(os.fstat(f.fileno()).st_size <= MAX_ARCHIVE, "archive too large")
            archive_sha = sha_file(f)
    except BaseException:
        archive.unlink()
        raise
    return dict(delta_sha256=digest(raw), archive_sha256=archive_sha,
                baseline_bom_sha256=baseline_sha, target_bom_sha256=target_sha,
                added_bytes=delta["added_bytes"], signature_verified=False,
                production_authorized=False)
