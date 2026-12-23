"""LAB recovery journal; separate from admission, not a transactional outbox."""
import hashlib
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from keep_demo_bridge import project_batch

def initialize_pending(path):
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS pending (tenant TEXT NOT NULL, batch TEXT NOT NULL, body TEXT NOT NULL, PRIMARY KEY(tenant,batch))")

def _connect(path):
    return sqlite3.connect(Path(path).resolve().as_uri()+"?mode=rw",uri=True,timeout=10)

def remember(path, deliveries, *, tenant):
    rows=project_batch(deliveries,tenant=tenant)
    body=json.dumps(rows,sort_keys=True,separators=(",",":"),allow_nan=False)
    batch=hashlib.sha256(body.encode()).hexdigest()
    with closing(_connect(path)) as db, db:
        db.execute("INSERT OR IGNORE INTO pending VALUES (?,?,?)",(tenant,batch,body))
        saved=db.execute("SELECT body FROM pending WHERE tenant=? AND batch=?",(tenant,batch)).fetchone()
        if saved!=(body,):
            raise ValueError("pending identity conflict")
    return batch

def resume(path, batch, *, tenant, core_port, token, evidence_port):
    with closing(_connect(path)) as db:
        saved=db.execute("SELECT body FROM pending WHERE tenant=? AND batch=?",(tenant,batch)).fetchone()
    if saved is None:
        raise ValueError("unknown pending publication")
    body=saved[0]
    if hashlib.sha256(body.encode()).hexdigest()!=batch:
        raise ValueError("pending integrity mismatch")
    from portal.e17_owned_ingestion import publish_owned
    result=publish_owned(json.loads(body),tenant=tenant,core_port=core_port,token=token,evidence_port=evidence_port)
    with closing(_connect(path)) as db, db:
        db.execute("DELETE FROM pending WHERE tenant=? AND batch=? AND body=?",(tenant,batch,body))
    return result
