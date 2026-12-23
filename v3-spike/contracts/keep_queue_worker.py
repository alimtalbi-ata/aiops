"""Explicit bounded LAB drain; trusted tenant, no background scheduler."""
import sqlite3
from pathlib import Path
from contextlib import closing
from keep_atomic_queue import _require
from keep_pending import resume

def drain(path, *, tenant, core_port, token, evidence_port, limit=20):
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
