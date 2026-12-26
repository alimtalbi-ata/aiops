"""Explicit bounded LAB drain; trusted tenant, no background scheduler."""
import sqlite3
import fcntl
import os
import stat
from pathlib import Path
from contextlib import closing
from keep_atomic_queue import _require
from keep_pending import resume

def drain(path, *, tenant, core_port, token, evidence_port, limit=20):
    """Serialize cooperating local workers; OS releases lock on process exit."""
    path=Path(path).resolve(strict=True)
    lock=path.with_name(path.name+".worker.lock")
    fd=os.open(lock,os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW|os.O_CLOEXEC,0o600)
    try:
        info=os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid() or info.st_mode & 0o077:
            raise PermissionError("unsafe worker lock")
        try:
            fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RuntimeError("queue worker busy") from exc
        return _drain(path,tenant=tenant,core_port=core_port,token=token,
                      evidence_port=evidence_port,limit=limit)
    finally:
        os.close(fd)

def _drain(path, *, tenant, core_port, token, evidence_port, limit=20):
    if type(limit) is not int or not 1<=limit<=20:
        raise ValueError("invalid drain limit")
    with closing(sqlite3.connect(Path(path).resolve().as_uri()+"?mode=ro",uri=True)) as db:
        db.execute("BEGIN")
        _require(db)
        batches=[row[0] for row in db.execute(
            "SELECT batch FROM pending WHERE tenant=? ORDER BY batch LIMIT ?",(tenant,limit))]
    results=[]
    for batch in batches:
        # Fail closed on publication failure; the pending row remains durable.
        result=resume(path,batch,tenant=tenant,core_port=core_port,
                      token=token,evidence_port=evidence_port)
        results.append((batch,result))
    return results
