"""Verify original AIOPS LAB ZIPs after a private storage owner has copied them.

No network, no extraction, no writes. POSIX mode is checked but neither remote
ACLs, encryption nor durability can be inferred from this file-level check.
"""
import argparse
import hashlib
import json
import os
import stat
from datetime import datetime, timezone
from pathlib import Path
from zipfile import BadZipFile, ZipFile

PINS = {
    15997237843: (47672261739, 5519470, "096b366ea0fba7c7a21ffeabf3ed46505a6ebbc989175a304c0dd8757889fd94"),
    15997432534: (47672261739, 2158929851, "e4562f8769cc214dab2d721ca1aa5769be61cb7dc34d55b0274d3223539caf0c"),
    16043296306: (47780479679, 5519564, "5b6209cd13cede4de0574569f7d422db4366f522ff232c5d7694aa5ddcefc932"),
    16043351432: (47780479679, 2159037738, "aa9bb2ece323063caafd06b1dd64de575c0041fb372f541676333dbcb9bb8179"),
    16046873955: (47792973691, 12173, "83ff7e474130dbfbe990240577be3a7a901c2933f2d2b428593e049bc21d027a"),
}


def require(ok, label):
    if not ok:
        raise ValueError(label)


def identity(st):
    return st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns


def check_bundle(root, aid, pin):
    run, count, expected = pin
    fd = os.open(f"{aid}.zip", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=root)
    with os.fdopen(fd,"rb") as f:
        start = os.fstat(f.fileno())
        require(stat.S_ISREG(start.st_mode) and start.st_uid==os.getuid()
                and start.st_nlink==1 and not start.st_mode & 0o077, "UNSAFE_FILE_MODE_OR_IDENTITY")
        require(start.st_size==count, "WRONG_SIZE")
        require(hashlib.file_digest(f,"sha256").hexdigest()==expected, "WRONG_SHA")
        f.seek(0)
        with ZipFile(f) as z:
            names=z.namelist()
            require(bool(names) and len(names)==len(set(names)) and z.testzip() is None, "ZIP_INTEGRITY")
        after=os.fstat(f.fileno())
        name=os.stat(f"{aid}.zip",dir_fd=root,follow_symlinks=False)
        require(identity(start)==identity(after)==identity(name), "CHANGED_DURING_READ")
        return {"artifact_id":aid,"origin_run":run,"status":"BYTES_AND_CRC_PASS",
                "size":count,"sha256":expected,"zip_members":len(names)}


def verify(directory):
    require(directory.absolute()==directory.resolve(strict=True), "SYMLINK_IN_VAULT_PATH")
    root=os.open(directory,os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info=os.fstat(root)
        require(info.st_uid==os.getuid() and not info.st_mode & 0o077, "UNSAFE_VAULT_MODE")
        results=[]
        for aid,pin in PINS.items():
            try:
                results.append(check_bundle(root,aid,pin))
            except FileNotFoundError:
                results.append({"artifact_id":aid,"status":"MISSING"})
            except ValueError as exc:
                results.append({"artifact_id":aid,"status":str(exc)})
            except (OSError,BadZipFile,RuntimeError,NotImplementedError):
                results.append({"artifact_id":aid,"status":"UNREADABLE_OR_UNSUPPORTED_ZIP"})
        accepted=sum(x["status"]=="BYTES_AND_CRC_PASS" for x in results)
        return {"classification":"AIOPS_LAB_VAULT_LOCAL_BYTES_ONLY",
                "checked_at_utc":datetime.now(timezone.utc).isoformat(),
                "all_original_bytes_verified":accepted==len(PINS),"verified_count":accepted,
                "copies":results,"private_storage_acl_attested":False,
                "durable_storage_attested":False,"production_authorized":False}
    finally:
        os.close(root)


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("directory",type=Path)
    try:
        receipt=verify(p.parse_args().directory)
    except (OSError,ValueError) as exc:
        raise SystemExit("Unsafe/unreadable vault: "+(str(exc) if isinstance(exc,ValueError) else type(exc).__name__))
    print(json.dumps(receipt,sort_keys=True))
    raise SystemExit(0 if receipt["all_original_bytes_verified"] else 2)
