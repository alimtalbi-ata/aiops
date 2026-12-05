"""Verify the five original private OCI ZIPs after download; no network or writes.

Pass one or more arguments ARTIFACT_ID=/path/to/original.zip. A partial input
can check individual files while other downloads finish, but is not a lot PASS.
The report intentionally omits local paths and does not attest durable storage.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import stat

EXPECTED = {
    "15859657056": {
        "bytes": 1516032158,
        "sha256": "3bf8a56eaa3ddba055e1b83fb3312621e111b47c997984e8846caf04fb3497e2"
    },
    "15860115620": {
        "bytes": 5016662,
        "sha256": "6ad0c4595112d1bbca5cf12c5f00d1b4acbdeeb57027744ebba931538d5a6609"
    },
    "15859950227": {
        "bytes": 115669,
        "sha256": "1e6c44c62a07cd5adabaceab0ea831d3e2cb5790fd3555bea01a84cc10f56dde"
    },
    "15859492535": {
        "bytes": 2925833,
        "sha256": "2151ce6a77755bba99e66fdcb67e9fcaff34e1aecb994e411550c0f104a7b466"
    },
    "15859432749": {
        "bytes": 491008144,
        "sha256": "80d182c4328c324f52f066b9a8f222c9fbc8d8fb7481ec95ffd9ccf9f41c01cc"
    }
}

def check_file(path, expected):
    try:
        if path.is_symlink() or not path.is_file():
            return {"status":"NOT_REGULAR_FILE"}
        initial=path.stat()
        if initial.st_size!=expected["bytes"]:
            return {"status":"SIZE_MISMATCH","bytes":initial.st_size}
        h=hashlib.sha256()
        with path.open("rb") as f:
            a=os.fstat(f.fileno())
            if not stat.S_ISREG(a.st_mode) or not os.path.samestat(initial,a):
                return {"status":"FILE_CHANGED"}
            for block in iter(lambda:f.read(4*1024*1024),b""):
                h.update(block)
            b=os.fstat(f.fileno())
        last=path.stat()
        if (not os.path.samestat(a,last) or
                (a.st_size,a.st_mtime_ns,a.st_ctime_ns)!=(b.st_size,b.st_mtime_ns,b.st_ctime_ns) or
                (b.st_size,b.st_mtime_ns,b.st_ctime_ns)!=(last.st_size,last.st_mtime_ns,last.st_ctime_ns)):
            return {"status":"FILE_CHANGED"}
        actual=h.hexdigest()
        return {"status":"MATCH" if actual==expected["sha256"] else "SHA256_MISMATCH",
                "bytes":last.st_size,"sha256":actual}
    except OSError:
        return {"status":"UNREADABLE"}

def check(args, expected=EXPECTED):
    supplied={}
    for token in args:
        ident,sep,path=token.partition("=")
        if not sep or ident not in expected or ident in supplied or not path:
            raise ValueError("use a known artifact ID once, in ID=PATH form")
        supplied[ident]=Path(path)
    if not supplied:
        raise ValueError("supply at least one original ZIP")
    observations={k:check_file(path,expected[k]) for k,path in supplied.items()}
    missing=sorted(set(expected)-set(supplied))
    status=("CHECK_FAILED" if any(v["status"]!="MATCH" for v in observations.values()) else
            ("PARTIAL_COPY_BYTES_MATCH" if missing else "PASS_ALL_ORIGINAL_COPY_BYTES_MATCH"))
    return {"result":status,"artifacts":observations,"missing":missing,"durable_storage_attested":False,
            "installation_qualified":False}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("copies",nargs="+",metavar="ID=PATH")
    a=parser.parse_args()
    try:
        result=check(a.copies)
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(result,sort_keys=True))
    return {"PASS_ALL_ORIGINAL_COPY_BYTES_MATCH":0,"PARTIAL_COPY_BYTES_MATCH":3}.get(result["result"],2)

if __name__=="__main__":
    raise SystemExit(main())
