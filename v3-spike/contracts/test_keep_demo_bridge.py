import unittest
from keep_adapter import normalize_with_evidence
from keep_demo_bridge import project_batch, observe_resolution

def delivery(instance="prometheus", tenant="lab", ci="disk1", severity="critical", status="firing"):
    env, raw = normalize_with_evidence({"name":"DiskPressure","severity":severity,"status":status}, tenant=tenant, instance=instance, ci=ci, domain="storage", delivery_id="delivery1", at="2026-12-23T12:00:00Z")
    return env, raw, instance

class BatchTests(unittest.TestCase):
    def test_multisource_and_duplicate(self):
        a, b = delivery(), delivery("grafana")
        rows = project_batch([a,b,a], tenant="lab")
        self.assertEqual(len(rows),2)
        self.assertNotEqual(rows[0]["id"],rows[1]["id"])
    def test_conflict(self):
        with self.assertRaises(ValueError):
            project_batch([delivery(),delivery(severity="warning")],tenant="lab")
    def test_scope(self):
        with self.assertRaises(PermissionError):
            project_batch([delivery(),delivery("grafana",tenant="other")],tenant="lab")
    def test_resource(self):
        with self.assertRaises(ValueError):
            project_batch([delivery(),delivery("grafana",ci="disk2")],tenant="lab")
    def test_bounds(self):
        for rows in ([],[delivery()]*21):
            with self.assertRaises(ValueError):
                project_batch(rows,tenant="lab")
    def test_resolved(self):
        with self.assertRaises(ValueError):
            project_batch([delivery(status="resolved")],tenant="lab")
    def test_tampering(self):
        env,raw,instance=delivery()
        with self.assertRaises(ValueError):
            project_batch([(env,raw+b" ",instance)],tenant="lab")

class ResolutionTests(unittest.TestCase):
    def test_resolution_replay_and_scope(self):
        for provider in ("prometheus","grafana","zabbix"):
            with self.subTest(provider=provider):
                env,raw,instance=delivery(instance=provider,status="resolved")
                observed=observe_resolution(env,raw,tenant="lab",instance=instance)
                self.assertEqual(observed,observe_resolution(env,raw,tenant="lab",instance=instance))
                self.assertEqual(observed["state"],"SOURCE_RESOLVED")
                self.assertEqual(observed["incident_state"],"UNKNOWN")
                self.assertEqual(observed["digest"],env["digest"])
                self.assertFalse(observed["production_authorized"])
                self.assertFalse(observed["incident_closure_authorized"])
                for tenant,source in (("other",instance),("lab","other")):
                    with self.assertRaises(PermissionError):
                        observe_resolution(env,raw,tenant=tenant,instance=source)

    def test_resolution_rejects_nonresolved_and_tampered(self):
        import hashlib
        for status in ("firing","acknowledged","suppressed","pending","maintenance"):
            env,raw,instance=delivery(status=status)
            with self.assertRaises(ValueError):
                observe_resolution(env,raw,tenant="lab",instance=instance)
        env,raw,instance=delivery(status="resolved")
        with self.assertRaises(ValueError):
            observe_resolution(env,raw+b" ",tenant="lab",instance=instance)
        altered=raw+b" "
        with self.assertRaises(ValueError):
            observe_resolution(dict(env,digest=hashlib.sha256(altered).hexdigest()),altered,tenant="lab",instance=instance)

    def test_resolution_journal_replay_conflict_and_no_publication(self):
        import datetime as dt
        import sqlite3
        import tempfile
        from pathlib import Path
        from contextlib import closing
        from keep_atomic_queue import initialize, admit_resolution
        now=dt.datetime(2026,12,23,12,tzinfo=dt.timezone.utc)
        env,raw,instance=delivery(status="resolved")
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"queue.db"
            initialize(path)
            def put(e=env,r=raw,tenant="lab",clock=now):
                return admit_resolution(path,e,r,tenant=tenant,instance=instance,now=clock)
            self.assertEqual(put()["admission"],"ACCEPT")
            self.assertEqual(put()["admission"],"DUPLICATE")
            changed,changed_raw,_=delivery(status="resolved",severity="warning")
            with self.assertRaisesRegex(ValueError,"identity conflict"):
                put(changed,changed_raw)
            with self.assertRaises(PermissionError):
                put(tenant="other")
            with self.assertRaises(ValueError):
                put(clock=now+dt.timedelta(seconds=301))
            with closing(sqlite3.connect(path)) as db:
                self.assertEqual(db.execute("SELECT count(*) FROM events").fetchone()[0],1)
                self.assertEqual(db.execute("SELECT count(*) FROM pending").fetchone()[0],0)
                import json
                self.assertEqual(json.loads(db.execute("SELECT body FROM events").fetchone()[0]),env)

class LifecycleTests(unittest.TestCase):
    def test_order_replay_ambiguity_and_scope(self):
        from keep_demo_bridge import lifecycle_snapshot
        from keep_replay import normalize_native_delivery,lifecycle_identity
        scope=dict(tenant="lab",instance="prometheus",ci="disk1")
        key=lifecycle_identity(**scope,provider_fingerprint="native123")
        def make(event,status,at,**patch):
            return normalize_native_delivery({"fingerprint":"native123","status":status},
                {"name":"DiskPressure","status":status,"severity":"critical"},
                **dict(scope,**patch),domain="storage",delivery_id=event,at=at,
                provider_fingerprint="native123")
        a=make("a","firing","2026-12-23T12:00:00Z")
        b=make("b","resolved","2026-12-23T12:01:00Z")
        def snapshot(items):
            return lifecycle_snapshot(items,**scope,lifecycle_id=key)
        expected=snapshot([a,b])
        self.assertEqual(expected,snapshot([b,a,b]))
        self.assertEqual(expected["state"],"SOURCE_RESOLVED")
        self.assertEqual(expected["observations"],2)
        self.assertFalse(expected["incident_closure_authorized"])
        c=make("c","firing","2026-12-23T12:01:00Z")
        self.assertEqual(snapshot([c,b,a])["state"],"AMBIGUOUS")
        d=make("d","firing","2026-12-23T12:02:00Z")
        self.assertEqual(snapshot([d,b,a])["state"],"SOURCE_FIRING")
        with self.assertRaises(PermissionError):
            snapshot([a,make("e","resolved","2026-12-23T12:01:00Z",tenant="other")])
        with self.assertRaises(ValueError):
            snapshot([a,(b[0],b[1]+b" ")])
        with self.assertRaisesRegex(ValueError,"identity conflict"):
            snapshot([a,make("a","resolved","2026-12-23T12:00:00Z")])

class LifecycleMigrationTests(unittest.TestCase):
    def test_migration_restart_and_integrity(self):
        import datetime as dt
        import sqlite3
        import tempfile
        from pathlib import Path
        from contextlib import closing
        from keep_atomic_queue import initialize, enqueue, migrate_lifecycle, admit_resolution, read_lifecycle_evidence
        now=dt.datetime(2026,12,23,12,tzinfo=dt.timezone.utc)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"queue.db"
            initialize(path)
            active=delivery()
            enqueue(path,[active],tenant="lab",now=now)
            with closing(sqlite3.connect(path)) as db:
                before=[db.execute("SELECT * FROM "+table).fetchall() for table in ("events","pending")]
            migrate_lifecycle(path)
            migrate_lifecycle(path)
            initialize(path)
            with closing(sqlite3.connect(path)) as db:
                self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0],2)
                self.assertEqual(before,[db.execute("SELECT * FROM "+table).fetchall() for table in ("events","pending")])
            self.assertIsNone(read_lifecycle_evidence(path,tenant="lab",instance=active[2],event=active[0]["event"]))
            env,raw,instance=delivery(instance="grafana",status="resolved")
            self.assertEqual(admit_resolution(path,env,raw,tenant="lab",instance=instance,now=now)["admission"],"ACCEPT")
            self.assertEqual(read_lifecycle_evidence(path,tenant="lab",instance=instance,event=env["event"]),(env,raw))
            self.assertIsNone(read_lifecycle_evidence(path,tenant="other",instance=instance,event=env["event"]))
            with closing(sqlite3.connect(path)) as db,db:
                self.assertEqual(db.execute("SELECT count(*) FROM pending").fetchone()[0],1)
                db.execute("UPDATE lifecycle_evidence SET evidence=?",(raw+b" ",))
            with self.assertRaisesRegex(ValueError,"integrity failure"):
                read_lifecycle_evidence(path,tenant="lab",instance=instance,event=env["event"])

    def test_v2_batch_conflict_rolls_back_evidence_and_events(self):
        import datetime as dt
        import sqlite3
        import tempfile
        from pathlib import Path
        from contextlib import closing
        from keep_atomic_queue import initialize, enqueue, migrate_lifecycle
        now=dt.datetime(2026,12,23,12,tzinfo=dt.timezone.utc)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"queue.db"
            initialize(path)
            migrate_lifecycle(path)
            enqueue(path,[delivery()],tenant="lab",now=now)
            def snapshot():
                with closing(sqlite3.connect(path)) as db:
                    return [db.execute("SELECT * FROM "+table+" ORDER BY 1,2").fetchall()
                            for table in ("events","pending","lifecycle_evidence")]
            before=snapshot()
            with self.assertRaisesRegex(ValueError,"identity conflict"):
                enqueue(path,[delivery(instance="grafana"),delivery(severity="warning")],tenant="lab",now=now)
            self.assertEqual(snapshot(),before)

    def test_migration_rollback_on_validation_failure(self):
        import sqlite3
        import tempfile
        from pathlib import Path
        from contextlib import closing
        from unittest.mock import patch
        from keep_atomic_queue import initialize, migrate_lifecycle
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"queue.db"
            initialize(path)
            with patch("keep_atomic_queue._require_v2",side_effect=ValueError("injected validation failure")):
                with self.assertRaisesRegex(ValueError,"injected validation failure"):
                    migrate_lifecycle(path)
            with closing(sqlite3.connect(path)) as db:
                self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0],1)
                self.assertIsNone(db.execute("SELECT name FROM sqlite_master WHERE name='lifecycle_evidence'").fetchone())
            migrate_lifecycle(path)

    def test_reconstruct_after_reopen(self):
        import datetime as dt
        import tempfile
        from pathlib import Path
        from keep_atomic_queue import initialize, migrate_lifecycle, enqueue, admit_resolution, reconstruct_lifecycle
        from keep_replay import normalize_native_delivery, lifecycle_identity
        scope=dict(tenant="lab",instance="prometheus",ci="disk1")
        key=lifecycle_identity(**scope,provider_fingerprint="native123")
        now=dt.datetime(2026,12,23,12,2,tzinfo=dt.timezone.utc)
        def make(event,status,at):
            return normalize_native_delivery({"fingerprint":"native123","status":status},
                {"name":"DiskPressure","status":status,"severity":"critical"},
                **scope,domain="storage",delivery_id=event,at=at,provider_fingerprint="native123")
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"queue.db"
            initialize(path)
            migrate_lifecycle(path)
            a,raw=make("a","firing","2026-12-23T12:00:00Z")
            enqueue(path,[(a,raw,"prometheus")],tenant="lab",now=now)
            def read(**patch):
                return reconstruct_lifecycle(path,**dict(scope,**patch),lifecycle_id=key)
            self.assertEqual(read()["state"],"SOURCE_FIRING")
            b,raw=make("b","resolved","2026-12-23T12:01:00Z")
            admit_resolution(path,b,raw,tenant="lab",instance="prometheus",now=now)
            self.assertEqual(read()["state"],"SOURCE_RESOLVED")
            self.assertFalse(read()["incident_closure_authorized"])
            self.assertEqual(read(tenant="other")["state"],"UNKNOWN")
            self.assertEqual(read()["observations"],2)
            # A valid but unlinked delivery makes the CI history incomplete.
            from keep_atomic_queue import list_lifecycles
            c,raw=normalize_native_delivery({"status":"firing"},
                {"name":"Unlinked","status":"firing","severity":"critical"},
                **scope,domain="storage",delivery_id="c",at="2026-12-23T12:02:00Z")
            enqueue(path,[(c,raw,"prometheus")],tenant="lab",now=now)
            self.assertEqual(read()["state"],"UNKNOWN")
            catalogue=list_lifecycles(path,**scope)
            self.assertFalse(catalogue["complete"])
            self.assertEqual(len(catalogue["items"]),1)
            self.assertEqual(catalogue["items"][0]["state"],"UNKNOWN")
            self.assertFalse(catalogue["items"][0]["incident_closure_authorized"])

class NativeFingerprintTests(unittest.TestCase):
    def test_provider_bound_identity(self):
        from keep_replay import native_fingerprint, lifecycle_identity
        for provider in ("prometheus","grafana"):
            self.assertEqual(native_fingerprint(provider,{"fingerprint":"abc"}),"abc")
            self.assertIsNone(native_fingerprint(provider,{}))
            with self.assertRaises(ValueError):
                native_fingerprint(provider,{"fingerprint":"bad value"})
        self.assertIsNone(native_fingerprint("zabbix",{"fingerprint":"abc"}))
        with self.assertRaises(ValueError):
            native_fingerprint("grafana",{"alerts":[]})
        with self.assertRaises(ValueError):
            native_fingerprint("unknown",{})
        scope=dict(tenant="lab",instance="prometheus",ci="disk1",provider_fingerprint="abc")
        self.assertNotEqual(lifecycle_identity(**scope),lifecycle_identity(**dict(scope,tenant="other")))
