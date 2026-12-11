"""Measure and change only a fixed-size tmpfs owned by this disposable fixture."""
import errno
import json
import os
from pathlib import Path
import sys
import time
from datetime import datetime,timezone

ROOT=Path("/lab-capacity")
FILL=ROOT/".lab-filler.bin"
LIMIT=1024**2
BLOCK=16384


def require(ok, message):
    if not ok:
        raise ValueError(message)


def measure():
    s=os.statvfs(ROOT)
    return {"total_bytes":s.f_blocks*s.f_frsize,"available_bytes":s.f_bavail*s.f_frsize}


def main(mode):
    require(os.getuid()==1000 and ROOT.is_mount() and ROOT.stat().st_uid==1000
            and any(row.split()[4]==str(ROOT) and " - tmpfs " in row for row in Path("/proc/self/mountinfo").read_text().splitlines()),
            "disposable uid-owned tmpfs required")
    before=measure()
    require(before["total_bytes"]==LIMIT,"unexpected lab volume")
    start=time.monotonic_ns()
    result=None
    written=0
    if mode=="fill":
        fd=os.open(FILL,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
        try:
            for i in range(LIMIT//BLOCK+2):
                try:
                    written+=os.write(fd,b"L"*BLOCK)
                except OSError as e:
                    require(e.errno==errno.ENOSPC,"different backing volume error")
                    result=e.errno
                    break
            require(result==errno.ENOSPC and FILL.stat().st_size==written,"no real exhaustion")
        finally:
            os.close(fd)
    elif mode=="reclaim":
        require(not FILL.is_symlink() and FILL.is_file() and FILL.stat().st_uid==1000,"foreign filler")
        FILL.unlink()
    elif mode!="observe":
        raise ValueError("unsupported operation")
    after=measure()
    if mode=="fill":require(after["available_bytes"]==0,"not full")
    if mode=="reclaim":require(after["available_bytes"]>before["available_bytes"],"space not reclaimed")
    print(json.dumps({"phase_operation":mode,"recorded_at":datetime.now(timezone.utc).isoformat(),
        "elapsed_ns":time.monotonic_ns()-start,"before":before,"after":after,"fill_bytes":written,
        "observed_errno":result,"scope":"DISPOSABLE_TMPFS_NOT_PER_USER_QUOTA","production_authorized":False}))
if __name__=="__main__":
    require(len(sys.argv)==2,"single fixture operation required")
    main(sys.argv[1])
