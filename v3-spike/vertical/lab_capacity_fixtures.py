"""Disposable capacity fixtures; no host disk exhaustion or external DB access."""
import tempfile
import sqlite3
from pathlib import Path

def storage_campaign(restore=True):
    with tempfile.TemporaryDirectory() as root:
        path=Path(root)/"fixture.bin"
        quota=65536
        def probe():
            used=sum(p.stat().st_size for p in Path(root).iterdir())
            return {"used_bytes":used,"free_bytes":quota-used,"quota_bytes":quota}
        before=probe()
        path.write_bytes(bytes(61440))
        incident=probe()
        if restore: path.unlink()
        after=probe()
        return {"incident_type":"DISK_CAPACITY","classification":"LAB_LOGICAL_QUOTA",
                "baseline":before,"incident":incident,"after":after,
                "verdict":"RECOVERED" if after["free_bytes"]>=32768 else "NOT_RECOVERED",
                "production_authorized":False,"worker_executions":0}

def sql_campaign(restore=True):
    # Real SQLite connections; admission limit is a local simulated pool.
    connections=[]
    with tempfile.TemporaryDirectory() as root:
        path=Path(root)/"lab.db"
        def probe():
            if len(connections)>=3:
                return {"active_connections":len(connections),"query_ok":False}
            with sqlite3.connect(path) as conn:
                ok=conn.execute("SELECT 1").fetchone()==(1,)
            conn.close()
            return {"active_connections":len(connections),"query_ok":ok}
        try:
            before=probe()
            for _ in range(3): connections.append(sqlite3.connect(path))
            incident=probe()
            if restore:
                while connections: connections.pop().close()
            after=probe()
            return {"incident_type":"DB_CONNECTION_SATURATION","classification":"LAB_SIMULATED_POOL",
                    "baseline":before,"incident":incident,"after":after,
                    "verdict":"RECOVERED" if after["query_ok"] else "NOT_RECOVERED",
                    "production_authorized":False,"worker_executions":0}
        finally:
            while connections: connections.pop().close()
