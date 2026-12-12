"""Export exactly one validated Storage receipt into a private GAMMA history root.

No model calls, no other journal records, no overwrite or live freshness claim.
The destination is a new directory, owned by the nonroot LAB coordinator.
"""
import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import stat
from ai_invocation_ledger import InvocationLedger
from enterprise_clock import EnterpriseClock
from enterprise_context import digest

def export_one(source, destination, run_id):
    source=Path(source)
    destination=Path(destination)
    parent=destination.parent
    if (not destination.is_absolute() or destination.resolve()!=destination
            or destination==source or not parent.is_dir() or parent.stat().st_uid!=os.getuid()
            or parent.stat().st_mode&0o077):
        raise ValueError("private new Storage export destination required")
    reader=EnterpriseClock.open_historical(source)
    snapshot=InvocationLedger.storage_review_snapshot(reader,run_id)
    record=snapshot["record"]
    raw=json.dumps(record,sort_keys=True,separators=(",",":"),allow_nan=False)
    sha=digest(record)
    if sha!=snapshot["record_sha256"]:
        raise ValueError("Storage receipt hash mismatch")
    # Exclusive directory creation; never replace a mounted or historical root.
    destination.mkdir(mode=0o700,exist_ok=False)
    target=InvocationLedger(destination)
    with closing(target.clock.connect()) as db,db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("INSERT INTO ai_storage_review_attempts VALUES(?,?,'COMPLETED',?,?)",
                   (run_id,record["context_sha256"],raw,sha))
    historical=EnterpriseClock.open_historical(destination)
    with closing(historical.connect()) as db:
        if (db.execute("PRAGMA integrity_check").fetchall()!=[("ok",)]
                or db.execute("SELECT COUNT(*) FROM ai_storage_review_attempts").fetchone()[0]!=1):
            raise ValueError("Storage export integrity failure")
    if InvocationLedger.storage_review_snapshot(historical,run_id)!=snapshot:
        raise ValueError("Storage export readback mismatch")
    return {"classification":"V3_STORAGE_GAMMA_HISTORY_EXPORT_ONLY","run_id":run_id,
            "record_sha256":sha,"destination":str(destination),"records_exported":1,
            "historical_only":True,"production_authorized":False,"action_authorized":False}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source",type=Path,required=True)
    parser.add_argument("--destination",type=Path,required=True)
    parser.add_argument("--run-id",required=True)
    args=parser.parse_args()
    print(json.dumps(export_one(args.source,args.destination,args.run_id),sort_keys=True))

if __name__=="__main__":
    main()
