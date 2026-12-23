import sys
import types
import unittest
from unittest.mock import patch, Mock
from test_keep_demo_bridge import delivery
from keep_owned_publication import publish_keep_lab

class PublicationTests(unittest.TestCase):
    def test_delegation(self):
        publisher = Mock(return_value={"production_authorized":False})
        module = types.SimpleNamespace(publish_owned=publisher)
        with patch.dict(sys.modules, {"portal.e17_owned_ingestion":module}):
            result = publish_keep_lab([delivery(),delivery()], tenant="lab", core_port=18001, token="x"*32, evidence_port=18002)
        self.assertEqual(result, {"production_authorized":False})
        args, kwargs = publisher.call_args
        self.assertEqual(len(args[0]),1)
        self.assertEqual(kwargs,dict(tenant="lab",core_port=18001,token="x"*32,evidence_port=18002))
    def test_invalid_never_publishes(self):
        publisher = Mock()
        with patch.dict(sys.modules, {"portal.e17_owned_ingestion":types.SimpleNamespace(publish_owned=publisher)}):
            with self.assertRaises(PermissionError):
                publish_keep_lab([delivery(tenant="other")],tenant="lab",core_port=18001,token="x"*32,evidence_port=18002)
        publisher.assert_not_called()

    def test_durable_cross_batch_conflict(self):
        import datetime as dt
        import tempfile
        from pathlib import Path
        from event_store import initialize, read
        from keep_owned_publication import publish_admitted_keep_lab
        publisher=Mock(return_value={"production_authorized":False})
        first=delivery()
        changed=delivery(severity="critical" if __import__("json").loads(first[1])["severity"]!="critical" else "warning")
        with tempfile.TemporaryDirectory() as tmp:
            store=Path(tmp)/"events.sqlite"
            initialize(store)
            now=dt.datetime.fromisoformat(first[0]["at"].replace("Z","+00:00"))
            kwargs=dict(store=store,now=now,tenant="lab",core_port=18001,token="x"*32,evidence_port=18002)
            with patch.dict(sys.modules,{"portal.e17_owned_ingestion":types.SimpleNamespace(publish_owned=publisher)}):
                publish_admitted_keep_lab([first],**kwargs)
                publish_admitted_keep_lab([first],**kwargs)
                with self.assertRaisesRegex(ValueError,"identity conflict"):
                    publish_admitted_keep_lab([changed],**kwargs)
            self.assertEqual(publisher.call_count,2)
            self.assertEqual(read(store,tenant="lab",instance=first[2],event=first[0]["event"]),first[0])

    def test_batch_conflict_rolls_back_new_identity(self):
        import datetime as dt
        import tempfile
        from pathlib import Path
        from event_store import initialize, read
        from keep_owned_publication import publish_admitted_keep_lab
        first=delivery()
        changed=delivery(severity="critical" if __import__("json").loads(first[1])["severity"]!="critical" else "warning")
        envelope,evidence,instance=first
        fresh=(dict(envelope,event="fresh-delivery"),evidence,instance)
        publisher=Mock(return_value={"production_authorized":False})
        with tempfile.TemporaryDirectory() as tmp:
            store=Path(tmp)/"events.sqlite"
            initialize(store)
            now=dt.datetime.fromisoformat(envelope["at"].replace("Z","+00:00"))
            kwargs=dict(store=store,now=now,tenant="lab",core_port=18001,token="x"*32,evidence_port=18002)
            with patch.dict(sys.modules,{"portal.e17_owned_ingestion":types.SimpleNamespace(publish_owned=publisher)}):
                publish_admitted_keep_lab([first],**kwargs)
                with self.assertRaisesRegex(ValueError,"identity conflict"):
                    publish_admitted_keep_lab([fresh,changed],**kwargs)
                self.assertEqual(publisher.call_count,1)
                self.assertIsNone(read(store,tenant="lab",instance=instance,event="fresh-delivery"))
                self.assertEqual(read(store,tenant="lab",instance=instance,event=envelope["event"]),envelope)
                publish_admitted_keep_lab([fresh],**kwargs)
                self.assertEqual(publisher.call_count,2)

    def test_retry_after_publisher_failure(self):
        import datetime as dt
        import tempfile
        from pathlib import Path
        from event_store import initialize, read
        from keep_owned_publication import publish_admitted_keep_lab
        first=delivery()
        envelope,_,instance=first
        publisher=Mock(side_effect=[ConnectionError("synthetic outage"),{"production_authorized":False}])
        with tempfile.TemporaryDirectory() as tmp:
            store=Path(tmp)/"events.sqlite"
            initialize(store)
            now=dt.datetime.fromisoformat(envelope["at"].replace("Z","+00:00"))
            kwargs=dict(store=store,now=now,tenant="lab",core_port=18001,token="x"*32,evidence_port=18002)
            with patch.dict(sys.modules,{"portal.e17_owned_ingestion":types.SimpleNamespace(publish_owned=publisher)}):
                with self.assertRaises(ConnectionError):
                    publish_admitted_keep_lab([first],**kwargs)
                self.assertEqual(read(store,tenant="lab",instance=instance,event=envelope["event"]),envelope)
                self.assertEqual(publish_admitted_keep_lab([first],**kwargs),{"production_authorized":False})
                self.assertEqual(publisher.call_count,2)
                with self.assertRaisesRegex(ValueError,"outside synthetic freshness window"):
                    publish_admitted_keep_lab([first],**dict(kwargs,now=now+dt.timedelta(seconds=301)))
                self.assertEqual(publisher.call_count,2)

    def test_pending_recovery_after_failure(self):
        import tempfile
        from pathlib import Path
        from keep_pending import initialize_pending, remember, resume
        publisher=Mock(side_effect=[ConnectionError("outage"),{"production_authorized":False}])
        with tempfile.TemporaryDirectory() as tmp:
            journal=Path(tmp)/"pending.sqlite"
            initialize_pending(journal)
            batch=remember(journal,[delivery()],tenant="lab")
            self.assertEqual(remember(journal,[delivery()],tenant="lab"),batch)
            kwargs=dict(tenant="lab",core_port=18001,token="x"*32,evidence_port=18002)
            with patch.dict(sys.modules,{"portal.e17_owned_ingestion":types.SimpleNamespace(publish_owned=publisher)}):
                with self.assertRaises(ConnectionError):
                    resume(journal,batch,**kwargs)
                with self.assertRaisesRegex(ValueError,"unknown pending"):
                    resume(journal,batch,**dict(kwargs,tenant="other"))
                self.assertEqual(publisher.call_count,1)
                self.assertEqual(resume(journal,batch,**kwargs),{"production_authorized":False})
                with self.assertRaisesRegex(ValueError,"unknown pending"):
                    resume(journal,batch,**kwargs)
                self.assertEqual(publisher.call_count,2)

    def test_atomic_queue_conflict_and_recovery(self):
        import datetime as dt
        import tempfile
        import sqlite3
        from pathlib import Path
        from keep_atomic_queue import initialize, enqueue
        from keep_pending import resume
        first=delivery()
        envelope,evidence,instance=first
        changed=delivery(severity="critical" if __import__("json").loads(evidence)["severity"]!="critical" else "warning")
        fresh=(dict(envelope,event="fresh-atomic"),evidence,instance)
        now=dt.datetime.fromisoformat(envelope["at"].replace("Z","+00:00"))
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"atomic.sqlite"
            initialize(path)
            batch=enqueue(path,[first],tenant="lab",now=now)
            self.assertEqual(enqueue(path,[first],tenant="lab",now=now),batch)
            with self.assertRaisesRegex(ValueError,"identity conflict"):
                enqueue(path,[fresh,changed],tenant="lab",now=now)
            with sqlite3.connect(path) as db:
                self.assertEqual(db.execute("SELECT count(*) FROM events").fetchone()[0],1)
                self.assertEqual(db.execute("SELECT count(*) FROM pending").fetchone()[0],1)
            publisher=Mock(side_effect=[ConnectionError("outage"),{"production_authorized":False}])
            with patch.dict(sys.modules,{"portal.e17_owned_ingestion":types.SimpleNamespace(publish_owned=publisher)}):
                kwargs=dict(tenant="lab",core_port=18001,token="x"*32,evidence_port=18002)
                with self.assertRaises(ConnectionError):
                    resume(path,batch,**kwargs)
                self.assertEqual(resume(path,batch,**kwargs),{"production_authorized":False})
            with sqlite3.connect(path) as db:
                self.assertEqual(db.execute("SELECT count(*) FROM events").fetchone()[0],1)
                self.assertEqual(db.execute("SELECT count(*) FROM pending").fetchone()[0],0)

    def test_worker_bounded_tenant_recovery(self):
        import datetime as dt
        import tempfile
        from pathlib import Path
        from keep_atomic_queue import initialize, enqueue
        from keep_queue_worker import drain
        first=delivery()
        envelope,evidence,instance=first
        now=dt.datetime.fromisoformat(envelope["at"].replace("Z","+00:00"))
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"atomic.sqlite"
            initialize(path)
            enqueue(path,[first],tenant="lab",now=now)
            enqueue(path,[(dict(envelope,event="second-worker"),evidence,instance)],tenant="lab",now=now)
            enqueue(path,[delivery(tenant="other")],tenant="other",now=now)
            publisher=Mock(side_effect=[ConnectionError("outage"),{"production_authorized":False},{"production_authorized":False},{"production_authorized":False}])
            kwargs=dict(tenant="lab",core_port=18001,token="x"*32,evidence_port=18002)
            with patch.dict(sys.modules,{"portal.e17_owned_ingestion":types.SimpleNamespace(publish_owned=publisher)}):
                with self.assertRaises(ConnectionError):
                    drain(path,limit=1,**kwargs)
                self.assertEqual(len(drain(path,limit=1,**kwargs)),1)
                self.assertEqual(len(drain(path,**kwargs)),1)
                self.assertEqual(drain(path,**kwargs),[])
                self.assertEqual(len(drain(path,**dict(kwargs,tenant="other"))),1)
                with self.assertRaises(ValueError):
                    drain(path,limit=21,**kwargs)
                self.assertEqual(publisher.call_count,4)

    def test_worker_lock_contention_and_release(self):
        import tempfile
        import os
        import fcntl
        from pathlib import Path
        from keep_atomic_queue import initialize
        from keep_queue_worker import drain
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"atomic.sqlite"
            initialize(path)
            lock=path.with_name(path.name+".worker.lock")
            fd=os.open(lock,os.O_CREAT|os.O_RDWR,0o600)
            kwargs=dict(tenant="lab",core_port=18001,token="x"*32,evidence_port=18002)
            try:
                fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
                with self.assertRaisesRegex(RuntimeError,"queue worker busy"):
                    drain(path,**kwargs)
            finally:
                os.close(fd)
            self.assertEqual(drain(path,**kwargs),[])
            lock.chmod(0o644)
            with self.assertRaises(PermissionError):
                drain(path,**kwargs)

    def test_connector_configuration_boundary(self):
        from keep_connector_config import validate, public_view
        config=dict(tenant="ACME",instance="collector-01",provider="prometheus",
                    secret_ref="secret://ACME/collector01",enabled=False)
        self.assertEqual(validate(config,tenant="ACME"),config)
        view=public_view(config,tenant="ACME")
        self.assertNotIn("secret_ref",view)
        self.assertFalse(view["enabled"])
        self.assertFalse(view["production_authorized"])
        for provider in ("prometheus","grafana","zabbix"):
            self.assertEqual(validate(dict(config,provider=provider),tenant="ACME")["provider"],provider)
        for changes in (dict(enabled=True),dict(enabled=0),dict(provider="unknown"),
                        dict(secret_ref="plaintext"),dict(secret_ref="secret://OTHER/key"),
                        dict(secret_ref="secret://ACME/../key"),dict(password="secret"),
                        dict(instance="bad/name")):
            with self.subTest(changes=changes),self.assertRaises(ValueError):
                validate(dict(config,**changes),tenant="ACME")
        with self.assertRaises(PermissionError):
            validate(config,tenant="OTHER")

    def test_connector_catalog_boundary(self):
        from keep_connector_config import validate_catalog, public_catalog
        a=dict(tenant="ACME",instance="a",provider="grafana",secret_ref="secret://ACME/a",enabled=False)
        b=dict(a,instance="b",provider="zabbix")
        self.assertEqual(validate_catalog([b,a],tenant="ACME"),[a,b])
        self.assertEqual(public_catalog([],tenant="ACME")["items"],[])
        self.assertNotIn("secret_ref",str(public_catalog([a,b],tenant="ACME")))
        for items in ([a,a],[a]*101,{},None):
            with self.assertRaises(ValueError):
                validate_catalog(items,tenant="ACME")
        with self.assertRaises(ValueError):
            validate_catalog([],tenant="")
        with self.assertRaises(PermissionError):
            validate_catalog([a],tenant="OTHER")
