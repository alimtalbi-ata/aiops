"""Dedicated LAB queue; explicit migration only for its owned schema."""
import hashlib
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from event_store import EVENT_DDL, _prepare, _admit_prepared
from keep_demo_bridge import project_batch

PENDING_DDL="CREATE TABLE pending (tenant TEXT NOT NULL, batch TEXT NOT NULL, body TEXT NOT NULL, PRIMARY KEY(tenant,batch))"
VERSION=1

def _layout(db):
    return db.execute("SELECT type,name,tbl_name,sql FROM sqlite_master ORDER BY name").fetchall()

def _require(db):
    if db.execute("PRAGMA user_version").fetchone()[0]==2:
        _require_v2(db)
        return
    with closing(sqlite3.connect(":memory:")) as ref:
        ref.execute(EVENT_DDL)
        ref.execute(PENDING_DDL)
        if db.execute("PRAGMA user_version").fetchone()[0]!=VERSION or _layout(db)!=_layout(ref):
            raise ValueError("unexpected atomic queue layout")

def initialize(path):
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        if not _layout(db) and db.execute("PRAGMA user_version").fetchone()[0]==0:
            db.execute(EVENT_DDL)
            db.execute(PENDING_DDL)
            db.execute("PRAGMA user_version=1")
        _require(db)

def enqueue(path, deliveries, *, tenant, now):
    rows=project_batch(deliveries,tenant=tenant)
    prepared=[_prepare(envelope,tenant=tenant,instance=instance,now=now)
              for envelope,_,instance in deliveries]
    body=json.dumps(rows,sort_keys=True,separators=(",",":"),allow_nan=False)
    batch=hashlib.sha256(body.encode()).hexdigest()
    with closing(sqlite3.connect(Path(path).resolve().as_uri()+"?mode=rw",uri=True,timeout=10)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        _require(db)
        for item, (_, evidence, _) in zip(prepared, deliveries):
            admission = _admit_prepared(db,item)
            _persist_evidence_if_v2(db,item,evidence,admission)
        db.execute("INSERT OR IGNORE INTO pending VALUES (?,?,?)",(tenant,batch,body))
        if db.execute("SELECT body FROM pending WHERE tenant=? AND batch=?",(tenant,batch)).fetchone()!=(body,):
            raise ValueError("pending identity conflict")
    return batch

def admit_resolution(path, envelope, evidence, *, tenant, instance, now):
    """Persist only the verified envelope; never enqueue an incident publication."""
    from keep_demo_bridge import observe_resolution
    observation = observe_resolution(envelope, evidence, tenant=tenant, instance=instance)
    prepared = _prepare(envelope, tenant=tenant, instance=instance, now=now)
    with closing(sqlite3.connect(Path(path).resolve().as_uri()+"?mode=rw",uri=True,timeout=10)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        _require(db)
        admission = _admit_prepared(db, prepared)
        _persist_evidence_if_v2(db,prepared,evidence,admission)
    return dict(observation, admission=admission)

EVIDENCE_DDL = """CREATE TABLE lifecycle_evidence (
    tenant TEXT NOT NULL, instance TEXT NOT NULL, event TEXT NOT NULL,
    evidence BLOB NOT NULL, PRIMARY KEY(tenant,instance,event),
    FOREIGN KEY(tenant,instance,event) REFERENCES events(tenant,instance,event))"""

def _require_v2(db):
    with closing(sqlite3.connect(":memory:")) as ref:
        for ddl in (EVENT_DDL,PENDING_DDL,EVIDENCE_DDL):
            ref.execute(ddl)
        if db.execute("PRAGMA user_version").fetchone()[0]!=2 or _layout(db)!=_layout(ref):
            raise ValueError("unexpected lifecycle queue layout")

def migrate_lifecycle(path):
    """Explicit offline LAB migration; preserve all v1 rows without backfill."""
    with closing(sqlite3.connect(Path(path).resolve().as_uri()+"?mode=rw",uri=True,timeout=10)) as db, db:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("BEGIN IMMEDIATE")
        if db.execute("PRAGMA user_version").fetchone()[0]==2:
            _require_v2(db)
            return
        _require(db)
        db.execute(EVIDENCE_DDL)
        db.execute("PRAGMA user_version=2")
        _require_v2(db)

def _persist_evidence_if_v2(db, prepared, evidence, admission):
    if db.execute("PRAGMA user_version").fetchone()[0]!=2:
        return
    key, _, serialized = prepared
    from keep_adapter import verify_evidence
    if not verify_evidence(json.loads(serialized),evidence):
        raise ValueError("invalid lifecycle evidence")
    existing = db.execute("SELECT evidence FROM lifecycle_evidence WHERE tenant=? AND instance=? AND event=?",key).fetchone()
    if admission == "DUPLICATE" and existing is None:
        return  # Historical v1 rows remain UNKNOWN; no implicit backfill.
    db.execute("INSERT OR IGNORE INTO lifecycle_evidence VALUES (?,?,?,?)",(*key,evidence))
    if db.execute("SELECT evidence FROM lifecycle_evidence WHERE tenant=? AND instance=? AND event=?",key).fetchone()!=(evidence,):
        raise ValueError("lifecycle evidence conflict")

def read_lifecycle_evidence(path, *, tenant, instance, event):
    """Trusted LAB scope only; legacy events have no reconstructible evidence."""
    from keep_adapter import _ID, verify_evidence
    for value in (tenant,instance,event):
        if not isinstance(value,str) or not _ID.fullmatch(value):
            raise ValueError("invalid evidence scope")
    with closing(sqlite3.connect(Path(path).resolve().as_uri()+"?mode=ro",uri=True,timeout=10)) as db:
        db.execute("BEGIN")
        _require(db)
        if db.execute("PRAGMA user_version").fetchone()[0]!=2:
            return None
        row=db.execute("""SELECT e.body,l.evidence FROM events e
            JOIN lifecycle_evidence l USING(tenant,instance,event)
            WHERE e.tenant=? AND e.instance=? AND e.event=?""",(tenant,instance,event)).fetchone()
        if row is None:
            return None
        envelope=json.loads(row[0])
        from event_store import VALIDATOR
        VALIDATOR.validate(envelope)
        if (envelope["tenant"],envelope["instance"],envelope["event"])!=(tenant,instance,event):
            raise ValueError("stored evidence scope mismatch")
        if not verify_evidence(envelope,row[1]):
            raise ValueError("stored evidence integrity failure")
        return envelope,row[1]

def reconstruct_lifecycle(path, *, tenant, instance, ci, lifecycle_id):
    """Bounded, read-only LAB reconstruction; never infer incident closure."""
    import re
    from keep_adapter import _ID, verify_evidence
    from event_store import VALIDATOR
    from keep_demo_bridge import lifecycle_snapshot
    if any(not isinstance(v,str) or not _ID.fullmatch(v) for v in (tenant,instance,ci)):
        raise ValueError("invalid lifecycle scope")
    if not isinstance(lifecycle_id,str) or not re.fullmatch(r"[0-9a-f]{64}",lifecycle_id):
        raise ValueError("invalid lifecycle identity")
    unknown = dict(state="UNKNOWN", observations=0, incident_state="UNKNOWN",
                   production_authorized=False, incident_closure_authorized=False)
    with closing(sqlite3.connect(Path(path).resolve().as_uri()+"?mode=ro",uri=True,timeout=10)) as db:
        db.execute("BEGIN")
        _require(db)
        if db.execute("PRAGMA user_version").fetchone()[0]!=2:
            return unknown
        rows=db.execute("""SELECT e.body,l.evidence FROM events e
            LEFT JOIN lifecycle_evidence l USING(tenant,instance,event)
            WHERE e.tenant=? AND e.instance=? ORDER BY e.event LIMIT 1001""",
            (tenant,instance)).fetchall()
        if len(rows)>1000:
            raise ValueError("lifecycle scan limit exceeded")
        deliveries=[]
        for body,raw in rows:
            env=json.loads(body)
            VALIDATOR.validate(env)
            if (env["tenant"],env["instance"])!=(tenant,instance):
                raise ValueError("stored lifecycle scope mismatch")
            if env["ci"]!=ci:
                continue
            if raw is None:
                return unknown
            if not verify_evidence(env,raw):
                raise ValueError("stored evidence integrity failure")
            payload=json.loads(raw)
            key=payload.get("lifecycle_id")
            if key is None:
                return unknown  # Match catalogue: incomplete CI history cannot prove state.
            if not isinstance(key,str) or not re.fullmatch(r"[0-9a-f]{64}",key):
                raise ValueError("invalid stored lifecycle identity")
            if key==lifecycle_id:
                deliveries.append((env,raw))
        if not deliveries:
            return unknown
        return lifecycle_snapshot(deliveries,tenant=tenant,instance=instance,ci=ci,lifecycle_id=lifecycle_id)

def list_lifecycles(path, *, tenant, instance, ci):
    """Bounded discovery of verified lifecycle identities; no raw evidence returned."""
    import re
    from keep_adapter import _ID, verify_evidence
    from event_store import VALIDATOR
    from keep_demo_bridge import lifecycle_snapshot
    if any(not isinstance(v,str) or not _ID.fullmatch(v) for v in (tenant,instance,ci)):
        raise ValueError("invalid lifecycle scope")
    result=dict(items=[],complete=False,production_authorized=False)
    with closing(sqlite3.connect(Path(path).resolve().as_uri()+"?mode=ro",uri=True,timeout=10)) as db:
        db.execute("BEGIN")
        _require(db)
        if db.execute("PRAGMA user_version").fetchone()[0]!=2:
            return result
        rows=db.execute("""SELECT e.body,l.evidence FROM events e
            LEFT JOIN lifecycle_evidence l USING(tenant,instance,event)
            WHERE e.tenant=? AND e.instance=? ORDER BY e.event LIMIT 1001""",
            (tenant,instance)).fetchall()
        if len(rows)>1000:
            raise ValueError("lifecycle scan limit exceeded")
        groups={}
        complete=True
        for body,raw in rows:
            env=json.loads(body)
            VALIDATOR.validate(env)
            if (env["tenant"],env["instance"])!=(tenant,instance):
                raise ValueError("stored lifecycle scope mismatch")
            if env["ci"]!=ci:
                continue
            if raw is None:
                complete=False
                continue
            if not verify_evidence(env,raw):
                raise ValueError("stored evidence integrity failure")
            key=json.loads(raw).get("lifecycle_id")
            if key is None:
                complete=False
                continue
            if not isinstance(key,str) or not re.fullmatch(r"[0-9a-f]{64}",key):
                raise ValueError("invalid stored lifecycle identity")
            groups.setdefault(key,[]).append((env,raw))
        if len(groups)>100:
            raise ValueError("lifecycle catalogue limit exceeded")
        for key,deliveries in sorted(groups.items()):
            snapshot=lifecycle_snapshot(deliveries,tenant=tenant,instance=instance,ci=ci,lifecycle_id=key)
            if not complete:
                snapshot=dict(snapshot,state="UNKNOWN")
            result["items"].append(dict(snapshot,lifecycle_id=key))
        result["complete"]=complete
        return result

def list_lifecycle_scopes(path, *, tenant):
    """Discover verified instance/CI pairs without exposing raw evidence."""
    from keep_adapter import _ID, verify_evidence
    from event_store import VALIDATOR
    if not isinstance(tenant,str) or not _ID.fullmatch(tenant):
        raise ValueError("invalid tenant")
    result=dict(items=[],complete=False,production_authorized=False)
    with closing(sqlite3.connect(Path(path).resolve().as_uri()+"?mode=ro",uri=True,timeout=10)) as db:
        db.execute("BEGIN")
        _require(db)
        if db.execute("PRAGMA user_version").fetchone()[0]!=2:
            return result
        rows=db.execute("""SELECT e.instance,e.event,e.body,l.evidence FROM events e
            LEFT JOIN lifecycle_evidence l USING(tenant,instance,event)
            WHERE e.tenant=? ORDER BY e.instance,e.event LIMIT 1001""",(tenant,)).fetchall()
        if len(rows)>1000:
            raise ValueError("scope scan limit exceeded")
        scopes=set()
        complete=True
        for instance,event,body,raw in rows:
            env=json.loads(body)
            VALIDATOR.validate(env)
            if (env["tenant"],env["instance"],env["event"])!=(tenant,instance,event):
                raise ValueError("stored scope mismatch")
            if raw is None:
                complete=False
                continue
            if not verify_evidence(env,raw):
                raise ValueError("stored evidence integrity failure")
            scopes.add((instance,env["ci"]))
        if len(scopes)>100:
            raise ValueError("scope catalogue limit exceeded")
        result["items"]=[dict(instance=i,ci=c) for i,c in sorted(scopes)]
        result["complete"]=complete
        return result
