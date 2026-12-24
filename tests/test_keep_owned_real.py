import os
import json
from pathlib import Path
import unittest
import uuid
from keep_replay import normalize_native_delivery
from keep_atomic_queue import initialize, enqueue
from keep_pending import resume
import datetime as dt
import tempfile
from core.v3_e17_lab_ownership import read_tenant
from core_read import read_catalog, read_run
from core_ingest import read_ingestion_evidence

class KeepRealPublication(unittest.TestCase):
    def test_multisource_replay(self):
        self.assertEqual(os.getenv("GITHUB_ACTIONS"),"true")
        self.assertEqual(os.getenv("DATABASE_URL"),"postgresql:///aiops_e17_grants")
        deliveries=[]
        replay=[]
        payloads=json.loads((Path(os.environ["RUNNER_TEMP"])/"keep-dtos.json").read_text())
        self.assertEqual(set(payloads),{"prometheus","grafana","zabbix"})
        for instance,payload in payloads.items():
            self.assertEqual(payload["first"]["status"],"firing")
            scope=dict(
                tenant="ACME",instance=instance,ci="NODE-CI-ROOT",
                domain="storage",delivery_id=uuid.uuid4().hex,
                at="2026-12-23T12:00:00Z")
            envelope,evidence=normalize_native_delivery(payload["native"],payload["first"],**scope)
            again,again_evidence=normalize_native_delivery(payload["native"],payload["second"],**scope)
            self.assertEqual((envelope,evidence),(again,again_evidence))
            deliveries.append((envelope,evidence,instance))
            replay.append((again,again_evidence,instance))
        kwargs=dict(tenant="ACME",core_port=1810,token=os.environ["AIOPS_INTERNAL_TOKEN"],evidence_port=1815)
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        store=Path(tmp.name)/"events.sqlite"
        initialize(store)
        now=dt.datetime(2026,12,23,12,tzinfo=dt.timezone.utc)
        def publish(items, **scope):
            batch=enqueue(store,items,tenant=scope["tenant"],now=now)
            return resume(store,batch,**scope)
        result=publish(deliveries,**kwargs)
        run=result["core"]["run"]
        self.assertEqual(read_tenant(run["incident_id"],run["run_id"]),"ACME")
        self.assertEqual(len(result["stored_evidence"]),3)
        self.assertFalse(result["production_authorized"])
        canonical=read_run(1810,kwargs["token"],run["run_id"])
        self.assertEqual(canonical["run"],run)
        self.assertFalse(canonical["production_authorized"])
        catalog=read_catalog(1810,kwargs["token"])
        matches=[item for item in catalog["items"] if item["run_id"]==run["run_id"]]
        self.assertEqual(len(matches),1)
        self.assertEqual(matches[0]["incident_id"],run["incident_id"])
        self.assertEqual(matches[0]["mode"],"DEMO")
        self.assertEqual(catalog["operational_decision"],"DENY")
        self.assertEqual(publish(replay,**kwargs),result)
        instance=deliveries[0][2]
        payload=payloads[instance]
        original=deliveries[0][0]
        changed_native=dict(payload["native"],synthetic_revision="conflict")
        changed,changed_evidence=normalize_native_delivery(changed_native,payload["first"],
            tenant="ACME",instance=instance,ci=original["ci"],domain=original["domain"],
            delivery_id=original["event"],at=original["at"])
        with self.assertRaisesRegex(ValueError,"identity conflict"):
            publish([(changed,changed_evidence,instance)],**kwargs)
        observed=read_ingestion_evidence(1815,run,result["correlation"]["incidents"][0],result["stored_evidence"])
        self.assertEqual(len(observed),3)
        self.assertEqual({x["evidence_id"] for x in observed},{x["evidence_id"] for x in result["stored_evidence"]})
        after=read_catalog(1810,kwargs["token"])
        self.assertEqual(sum(x["run_id"]==run["run_id"] for x in after["items"]),1)
        with self.assertRaises(PermissionError):
            publish(deliveries,**dict(kwargs,tenant="OTHER"))

        (Path(os.environ["RUNNER_TEMP"])/"keep-run-id").write_text(run["run_id"])

    def test_connector_repository_real_postgres(self):
        from keep_connector_repository import replace_catalog, read_catalog
        from shared.db import db
        self.assertEqual(os.getenv("DATABASE_URL"),"postgresql:///aiops_e17_grants")
        a=dict(tenant="KEEPTESTA",instance="collector",provider="grafana",
               secret_ref="secret://KEEPTESTA/key",enabled=False)
        b=dict(a,tenant="KEEPTESTB",secret_ref="secret://KEEPTESTB/key",provider="zabbix")
        try:
            expected=replace_catalog([a],tenant="KEEPTESTA")
            other=replace_catalog([b],tenant="KEEPTESTB")
            self.assertEqual(read_catalog(tenant="KEEPTESTA"),expected)
            self.assertEqual(read_catalog(tenant="KEEPTESTB"),other)
            self.assertNotIn("secret_ref",str(expected))
            with self.assertRaises(PermissionError):
                replace_catalog([b],tenant="KEEPTESTA")
            self.assertEqual(read_catalog(tenant="KEEPTESTA"),expected)
            with self.assertRaises(Exception):
                with db() as c:
                    c.execute("INSERT INTO aiops.keep_connector_lab VALUES (%s,%s,%s,%s)",
                              ("KEEPTESTA","invalid","grafana","secret://KEEPTESTB/key"))
            self.assertEqual(read_catalog(tenant="KEEPTESTA"),expected)
            replace_catalog([],tenant="KEEPTESTA")
            self.assertEqual(read_catalog(tenant="KEEPTESTA")["items"],[])
            self.assertEqual(read_catalog(tenant="KEEPTESTB"),other)
        finally:
            for tenant in ("KEEPTESTA","KEEPTESTB"):
                replace_catalog([],tenant=tenant)

    def test_private_keep_api_real_postgres(self):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        from portal.keep_lab_api import build_router
        from keep_connector_repository import replace_catalog
        tenant="KEEPAPI"
        token="a"*48
        route="/api/v1/lab/connectors/keep"
        app=FastAPI()
        app.include_router(build_router(tenant=tenant,token=token))
        headers={"Authorization":"Bearer "+token}
        config=dict(tenant=tenant,instance="grafana01",provider="grafana",
                    secret_ref="secret://KEEPAPI/key",enabled=False)
        replace_catalog([],tenant=tenant)
        try:
            with TestClient(app) as client:
                self.assertEqual(client.get(route).status_code,401)
                self.assertEqual(client.put(route,content=b"invalid").status_code,401)
                self.assertEqual(client.get(route,headers={"Authorization":"Bearer "+"b"*48}).status_code,401)
                checked=client.post(route+"/validate",headers=headers,json=[config])
                self.assertEqual(checked.status_code,200)
                self.assertEqual(client.get(route,headers=headers).json()["items"],[])
                saved=client.put(route,headers=headers,json=[config])
                self.assertEqual(saved.status_code,200)
                self.assertEqual(saved.headers["cache-control"],"no-store")
                self.assertNotIn("secret_ref",saved.text)
                self.assertEqual(client.get(route,headers=headers).json(),saved.json())
                self.assertEqual(client.put(route,headers=headers,json=[dict(config,tenant="OTHER")]).status_code,400)
                self.assertEqual(client.put(route,headers=headers,json=[dict(config,enabled=True)]).status_code,400)
                self.assertEqual(client.put(route,headers=headers,content=b"x"*65537).status_code,413)
                self.assertEqual(client.get(route,headers=headers).json(),saved.json())
        finally:
            replace_catalog([],tenant=tenant)

    def test_keep_loopback_restart(self):
        import subprocess,sys,time,httpx
        from keep_connector_repository import replace_catalog
        tenant="KEEPRESTART"
        token="r"*48
        env=dict(os.environ,AIOPS_KEEP_LAB_TENANT=tenant,AIOPS_KEEP_LAB_TOKEN=token)
        url="http://127.0.0.1:1819/api/v1/lab/connectors/keep"
        headers={"Authorization":"Bearer "+token}
        config=dict(tenant=tenant,instance="prom01",provider="prometheus",
                    secret_ref="secret://KEEPRESTART/key",enabled=False)
        def start():
            proc=subprocess.Popen([sys.executable,"-m","portal.keep_lab_server"],env=env)
            try:
                for _ in range(100):
                    if proc.poll() is not None:
                        raise RuntimeError("Keep LAB server exited")
                    try:
                        if httpx.get(url,timeout=1,trust_env=False).status_code==401:
                            return proc
                    except httpx.TransportError:
                        pass
                    time.sleep(.1)
                raise RuntimeError("Keep LAB startup timeout")
            except BaseException:
                stop(proc)
                raise
        def stop(proc):
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5)
        replace_catalog([],tenant=tenant)
        proc=None
        try:
            proc=start()
            with httpx.Client(timeout=5,trust_env=False) as client:
                self.assertEqual(client.get(url).status_code,401)
                from portal.keep_lab_gateway import request_catalog
                checked=request_catalog(tenant=tenant,token=token,operation="validate",configs=[config])
                self.assertEqual(checked["items"][0]["instance"],"prom01")
                self.assertEqual(request_catalog(tenant=tenant,token=token)["items"],[])
                persisted=request_catalog(tenant=tenant,token=token,operation="replace",configs=[config])
                saved=client.put(url,headers=headers,json=[config])
                self.assertEqual(saved.json(),persisted)
                self.assertEqual(saved.status_code,200)
                self.assertNotIn("secret_ref",saved.text)
                from portal.keep_authorized_write import catalogue_revision
                before=catalogue_revision(persisted)
                stop(proc)
                proc=None
                proc=start()
                self.assertEqual(catalogue_revision(request_catalog(tenant=tenant,token=token)),before)
                self.assertEqual(client.get(url,headers=headers).json(),saved.json())
                self.assertEqual(request_catalog(tenant=tenant,token=token),persisted)
                with self.assertRaises(ValueError):
                    request_catalog(tenant="OTHER",token=token)
                with self.assertRaises(RuntimeError):
                    request_catalog(tenant=tenant,token="x"*48)
                self.assertEqual(client.get(url,headers={"Authorization":"Bearer "+"x"*48}).status_code,401)
        finally:
            if proc is not None:
                stop(proc)
            replace_catalog([],tenant=tenant)

    def test_keep_explicit_grants_real_postgres(self):
        import time
        from types import SimpleNamespace
        from unittest.mock import patch
        from shared.db import db
        from portal.keep_connector_permission import check_permission
        from portal.keep_connector_grant_source import read_grant
        actor=SimpleNamespace(issuer="https://lab.invalid/oidc",audience="lab",
                              subject="keep-ci",tenant_id="KEEPGRANT")
        session=SimpleNamespace(identity=actor)
        def grant(permission,expires,revoked=False):
            with db() as c:
                c.execute("INSERT INTO aiops.keep_connector_lab_grants VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (tenant_id,issuer,audience,subject,permission) DO UPDATE SET expires_at=EXCLUDED.expires_at,revoked=EXCLUDED.revoked",
                          (actor.tenant_id,actor.issuer,actor.audience,actor.subject,permission,expires,revoked))
        try:
            with patch("portal.keep_connector_permission._session_from_cookie",return_value=session):
                def check(op):
                    return check_permission(object(),operation=op,read_grant=read_grant)
                self.assertIsNone(check("read"))
                grant("keep:read",int(time.time())+300)
                self.assertEqual(check("read").tenant,"KEEPGRANT")
                self.assertIsNone(check("replace"))
                grant("keep:configure",int(time.time())-1)
                self.assertIsNone(check("replace"))
                grant("keep:configure",int(time.time())+300,True)
                self.assertIsNone(check("replace"))
                grant("keep:configure",int(time.time())+300)
                self.assertEqual(check("replace").permission,"keep:configure")
                actor.tenant_id="OTHER"
                self.assertIsNone(check("read"))
                self.assertIsNone(check("replace"))
            with patch("portal.keep_connector_permission._session_from_cookie",return_value=None):
                self.assertIsNone(check_permission(object(),operation="read",read_grant=read_grant))
        finally:
            with db() as c:
                c.execute("DELETE FROM aiops.keep_connector_lab_grants WHERE tenant_id=%s AND subject=%s",("KEEPGRANT","keep-ci"))

    def test_keep_browser_routes_fail_closed(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        from portal.keep_browser_api import build_router
        app=FastAPI()
        app.include_router(build_router(tenant="KEEPWEB",token="x"*48))
        client=TestClient(app)
        url="/api/portal/lab/keep"
        origin="https://portal.lab.invalid"
        with patch("portal.keep_browser_api.check_permission") as permission, patch("portal.keep_browser_api._config",return_value=SimpleNamespace(origin=origin)), patch("portal.keep_browser_api.request_catalog",return_value={"items":[],"production_authorized":False}) as gateway:
            permission.return_value=None
            self.assertEqual(client.get(url).status_code,403)
            permission.return_value=SimpleNamespace(tenant="OTHER")
            self.assertEqual(client.get(url).status_code,403)
            permission.return_value=SimpleNamespace(tenant="KEEPWEB")
            self.assertEqual(client.post(url+"/validate",json=[]).status_code,403)
            self.assertEqual(client.post(url+"/validate",json=[],headers={"Origin":"https://other.invalid"}).status_code,403)
            self.assertEqual(client.post(url+"/validate",json=[{}],headers={"Origin":origin}).status_code,400)
            self.assertEqual(client.put(url,json=[]).status_code,403)
            gateway.assert_not_called()
            self.assertEqual(client.get(url).status_code,200)
            self.assertEqual(client.post(url+"/validate",json=[],headers={"Origin":origin}).status_code,200)
            self.assertEqual(gateway.call_count,2)
            gateway.side_effect=RuntimeError("private detail")
            response=client.get(url)
            self.assertEqual(response.status_code,503)
            self.assertNotIn("private detail",response.text)

    def test_keep_authorized_write_real_postgres(self):
        import time
        from shared.db import db
        from portal.keep_connector_permission import Scope
        from portal.keep_authorized_write import replace_authorized
        from keep_connector_repository import read_catalog, replace_catalog
        tenant="KEEPWRITE"
        scope=Scope("https://lab.invalid/oidc","lab","writer",tenant,"keep:configure")
        config=dict(tenant=tenant,instance="prom01",provider="prometheus",
                    secret_ref="secret://KEEPWRITE/prom01",enabled=False)
        def grant(revoked=False):
            with db() as c:
                c.execute("INSERT INTO aiops.keep_connector_lab_grants VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (tenant_id,issuer,audience,subject,permission) DO UPDATE SET revoked=EXCLUDED.revoked,expires_at=EXCLUDED.expires_at",
                          (tenant,scope.issuer,scope.audience,scope.subject,scope.permission,int(time.time())+300,revoked))
        try:
            replace_catalog([],tenant=tenant)
            with self.assertRaises(PermissionError):
                replace_authorized([config],scope=scope,session_is_current=lambda:True)
            grant()
            result=replace_authorized([config],scope=scope,session_is_current=lambda:True)
            self.assertEqual(read_catalog(tenant=tenant),result)
            checks=iter([True,False])
            with self.assertRaises(PermissionError):
                replace_authorized([],scope=scope,session_is_current=lambda:next(checks))
            self.assertEqual(read_catalog(tenant=tenant),result)
            grant(True)
            with self.assertRaises(PermissionError):
                replace_authorized([],scope=scope,session_is_current=lambda:True)
            self.assertEqual(read_catalog(tenant=tenant),result)
            grant()
            self.assertEqual(replace_authorized([],scope=scope,session_is_current=lambda:True)["items"],[])
        finally:
            replace_catalog([],tenant=tenant)
            with db() as c:
                c.execute("DELETE FROM aiops.keep_connector_lab_grants WHERE tenant_id=%s",(tenant,))

    def test_keep_browser_put_real_postgres(self):
        import time
        from portal.keep_authorized_write import catalogue_revision
        from types import SimpleNamespace
        from unittest.mock import patch
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        from shared.db import db
        from portal.keep_browser_api import build_router
        from keep_connector_repository import read_catalog, replace_catalog
        tenant="KEEPHTTP"
        actor=SimpleNamespace(issuer="https://lab.invalid/oidc",audience="lab",
                              subject="http-writer",tenant_id=tenant)
        session=SimpleNamespace(identity=actor)
        origin="https://portal.lab.invalid"
        app=FastAPI()
        app.include_router(build_router(tenant=tenant,token="x"*48,bindings={("grafana","graf01"):"secret://KEEPHTTP/graf01"}))
        client=TestClient(app)
        url="/api/portal/lab/keep"
        config=dict(tenant=tenant,instance="graf01",provider="grafana",
                    secret_ref="secret://KEEPHTTP/graf01",enabled=False)
        try:
            replace_catalog([],tenant=tenant)
            with patch("portal.keep_browser_api._config",return_value=SimpleNamespace(origin=origin)), patch("portal.keep_browser_api._session_from_cookie",return_value=session), patch("portal.keep_connector_permission._session_from_cookie",return_value=session):
                self.assertEqual(client.put(url,json=[{"provider":"grafana","instance":"graf01"}],headers={"Origin":origin}).status_code,403)
                with db() as c:
                    c.execute("INSERT INTO aiops.keep_connector_lab_grants VALUES (%s,%s,%s,%s,%s,%s,%s)",
                              (tenant,actor.issuer,actor.audience,actor.subject,"keep:configure",int(time.time())+300,False))
                self.assertEqual(client.put(url,json=[],headers={"Origin":origin}).status_code,428)
                headers={"Origin":origin,"If-Match":'"'+catalogue_revision(read_catalog(tenant=tenant))+'"'}
                response=client.put(url,json=[{"provider":"grafana","instance":"graf01"}],headers=headers)
                self.assertEqual(response.status_code,200,response.text)
                self.assertEqual(response.json(),read_catalog(tenant=tenant))
                self.assertNotIn("secret_ref",response.text)
                self.assertEqual(client.put(url,json=[],headers=headers).status_code,409)
                self.assertEqual(read_catalog(tenant=tenant),response.json())
                with db() as c:
                    c.execute("UPDATE aiops.keep_connector_lab_grants SET revoked=true WHERE tenant_id=%s",(tenant,))
                self.assertEqual(client.put(url,json=[],headers={"Origin":origin}).status_code,403)
                self.assertEqual(read_catalog(tenant=tenant),response.json())
        finally:
            replace_catalog([],tenant=tenant)
            with db() as c:
                c.execute("DELETE FROM aiops.keep_connector_lab_grants WHERE tenant_id=%s",(tenant,))

    def test_keep_named_operator_boundary(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from fastapi.testclient import TestClient
        from portal.keep_named_operator_app import compose_operator_app
        origin="https://keep.lab.invalid"
        with patch("portal.oidc_session._config",return_value=SimpleNamespace(origin=origin)):
            app=compose_operator_app(tenant="KEEPUI",token="x"*48)
            client=TestClient(app,base_url=origin)
            self.assertEqual(client.get("/").status_code,401)
            self.assertEqual(client.get("/keep-ui.js").status_code,401)
            self.assertEqual(client.get("/",headers={"Host":"other.invalid"}).status_code,403)
            self.assertEqual(client.get("/",headers={"X-Forwarded-Proto":"https"}).status_code,403)
            self.assertEqual(TestClient(app,base_url="http://keep.lab.invalid").get("/").status_code,403)
            self.assertEqual(client.put("/api/portal/lab/keep",json=[]).status_code,403)
            with patch("portal.oidc_session._session_from_cookie",return_value=object()):
                response=client.get("/")
                self.assertEqual(response.status_code,200)
                self.assertIn("keep-refresh",response.text)
                self.assertIn("script-src 'self'",response.headers["content-security-policy"])
                self.assertEqual(response.headers["cache-control"],"no-store")
                self.assertNotIn("x"*48,response.text)
                script=client.get("/keep-ui.js")
                self.assertEqual(script.status_code,200)
                self.assertIn("/api/portal/lab/keep",script.text)
                self.assertNotIn("x"*48,script.text)

    def test_keep_server_secret_bindings(self):
        from portal.keep_secret_bindings import build_bindings, resolve_drafts
        tenant="KEEPBIND"
        config=dict(tenant=tenant,provider="grafana",instance="graf01",
                    secret_ref="secret://KEEPBIND/graf01",enabled=False)
        bindings=build_bindings([config],tenant=tenant)
        draft=dict(provider="grafana",instance="graf01")
        self.assertEqual(resolve_drafts([draft],tenant=tenant,bindings=bindings),[config])
        with self.assertRaises(TypeError):
            bindings[("grafana","graf01")]="secret://KEEPBIND/other"
        for bad in ([dict(draft,secret_ref="secret://KEEPBIND/other")],
                    [dict(draft,enabled=True)],[draft,draft], [draft]*101):
            with self.assertRaises((ValueError,PermissionError)):
                resolve_drafts(bad,tenant=tenant,bindings=bindings)
        with self.assertRaises(PermissionError):
            resolve_drafts([dict(draft,instance="unknown")],tenant=tenant,bindings=bindings)
        with self.assertRaises((ValueError,PermissionError)):
            resolve_drafts([draft],tenant="OTHER",bindings=bindings)

    def test_authenticated_keep_ingress(self):
        import tempfile, sqlite3
        from pathlib import Path
        from datetime import datetime, timezone
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        from keep_atomic_queue import initialize
        from portal.keep_ingress_lab import build_router
        with tempfile.TemporaryDirectory() as directory:
            store=Path(directory)/"queue.db"
            initialize(store)
            now=datetime(2026,12,23,10,0,tzinfo=timezone.utc)
            token="i"*48
            app=FastAPI()
            app.include_router(build_router(tenant="KEEPINGRESS",instance="prom01",domain="system",ci="node01",token=token,store=store,clock=lambda:now,formatter=lambda native:dict(name=native["name"],status="firing",severity="critical")))
            client=TestClient(app)
            url="/api/v1/lab/keep-ingress"
            headers={"Authorization":"Bearer "+token}
            body=dict(delivery_id="delivery01",at="2026-12-23T10:00:00Z",native={"name":"CPU"})
            self.assertEqual(client.post(url,json=body).status_code,401)
            self.assertEqual(client.post(url,json=body,headers={"Authorization":"Bearer "+"x"*48}).status_code,401)
            self.assertEqual(client.post(url,json=dict(body,tenant="OTHER"),headers=headers).status_code,400)
            first=client.post(url,json=body,headers=headers)
            self.assertEqual(first.status_code,202,first.text)
            self.assertFalse(first.json()["production_authorized"])
            self.assertEqual(client.post(url,json=body,headers=headers).json(),first.json())
            self.assertEqual(client.post(url,json=dict(body,native={"name":"Different"}),headers=headers).status_code,400)
            self.assertEqual(client.post(url,content=b"x"*65537,headers=headers).status_code,413)
            with sqlite3.connect(store) as db:
                self.assertEqual(db.execute("SELECT count(*) FROM pending").fetchone()[0],1)

    def test_ingress_with_actual_keep_fixtures(self):
        import json, tempfile, sqlite3
        from pathlib import Path
        from datetime import datetime, timezone
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        from keep_atomic_queue import initialize
        from portal.keep_ingress_lab import build_router
        fixtures=json.loads((Path(os.environ["RUNNER_TEMP"])/"keep-dtos.json").read_text())
        self.assertEqual(set(fixtures),{"prometheus","grafana","zabbix"})
        with tempfile.TemporaryDirectory() as directory:
            store=Path(directory)/"queue.db"
            initialize(store)
            now=datetime(2026,12,23,12,0,tzinfo=timezone.utc)
            for provider,fixture in fixtures.items():
                with self.subTest(provider=provider):
                    app=FastAPI()
                    def formatter(native):
                        self.assertEqual(native,fixture["native"])
                        return fixture["first"]
                    app.include_router(build_router(tenant="KEEPFIXTURE",instance=provider,domain="system",ci="node01",token="f"*48,store=store,clock=lambda:now,formatter=formatter))
                    client=TestClient(app)
                    body=dict(delivery_id="delivery01",at="2026-12-23T12:00:00Z",native=fixture["native"])
                    response=client.post("/api/v1/lab/keep-ingress",json=body,headers={"Authorization":"Bearer "+"f"*48})
                    self.assertEqual(response.status_code,202,response.text)
                    self.assertFalse(response.json()["production_authorized"])
            with sqlite3.connect(store) as db:
                self.assertEqual(db.execute("SELECT count(*) FROM pending").fetchone()[0],3)
            from keep_queue_worker import drain
            results=drain(store,tenant="KEEPFIXTURE",core_port=1810,token=os.environ["AIOPS_INTERNAL_TOKEN"],evidence_port=1815,limit=3)
            self.assertEqual(len(results),3)
            self.assertEqual(len({batch for batch,_ in results}),3)
            for batch,result in results:
                self.assertRegex(batch,r"^[a-f0-9]{64}$")
                run=result["core"]["run"]
                self.assertEqual(read_tenant(run["incident_id"],run["run_id"]),"KEEPFIXTURE")
                self.assertFalse(result["production_authorized"])
                self.assertEqual(len(read_ingestion_evidence(1815,run,result["correlation"]["incidents"][0],result["stored_evidence"])),1)
            self.assertEqual(drain(store,tenant="KEEPFIXTURE",core_port=1810,token=os.environ["AIOPS_INTERNAL_TOKEN"],evidence_port=1815),[])
            from keep_connector_repository import replace_catalog, read_catalog
            configs=[dict(tenant="KEEPFIXTURE",instance=p,provider=p,secret_ref="secret://KEEPFIXTURE/"+p,enabled=False) for p in sorted(fixtures)]
            try:
                replace_catalog(configs,tenant="KEEPFIXTURE")
                self.assertEqual(len(read_catalog(tenant="KEEPFIXTURE")["items"]),3)
                replace_catalog([],tenant="KEEPFIXTURE")
                self.assertEqual(read_catalog(tenant="KEEPFIXTURE")["items"],[])
                for _,result in results:
                    run=result["core"]["run"]
                    self.assertEqual(read_tenant(run["incident_id"],run["run_id"]),"KEEPFIXTURE")
                    self.assertEqual(read_run(1810,os.environ["AIOPS_INTERNAL_TOKEN"],run["run_id"])["run"],run)
                    observed=read_ingestion_evidence(1815,run,result["correlation"]["incidents"][0],result["stored_evidence"])
                    self.assertEqual({x["evidence_id"]:x["payload_hash"] for x in observed},{x["evidence_id"]:x["payload_hash"] for x in result["stored_evidence"]})
                with sqlite3.connect(store) as db:
                    self.assertEqual(db.execute("SELECT count(*) FROM pending").fetchone()[0],0)
            finally:
                replace_catalog([],tenant="KEEPFIXTURE")

    def test_resolution_ingress_does_not_enqueue(self):
        import sqlite3
        from contextlib import closing
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        from portal.keep_ingress_lab import build_router
        with tempfile.TemporaryDirectory() as directory:
            store=Path(directory)/"queue.db"
            initialize(store)
            now=dt.datetime(2026,12,23,12,tzinfo=dt.timezone.utc)
            app=FastAPI()
            app.include_router(build_router(tenant="KEEPRESOLVE",instance="prom01",domain="system",ci="node01",token="r"*48,store=store,clock=lambda:now,formatter=lambda native:dict(name=native["name"],status=native["status"],severity="critical")))
            client=TestClient(app)
            url="/api/v1/lab/keep-ingress"
            headers={"Authorization":"Bearer "+"r"*48}
            body=dict(delivery_id="resolved01",at="2026-12-23T12:00:00Z",native={"name":"CPU","status":"resolved"})
            self.assertEqual(client.post(url,json=body).status_code,401)
            first=client.post(url,json=body,headers=headers)
            self.assertEqual(first.status_code,202,first.text)
            self.assertNotIn("batch",first.json())
            self.assertEqual(first.json()["observation"]["admission"],"ACCEPT")
            self.assertFalse(first.json()["observation"]["incident_closure_authorized"])
            replay=client.post(url,json=body,headers=headers)
            self.assertEqual(replay.status_code,202,replay.text)
            self.assertEqual(replay.json()["observation"]["admission"],"DUPLICATE")
            self.assertEqual(client.post(url,json=dict(body,native={"name":"Other","status":"resolved"}),headers=headers).status_code,400)
            with closing(sqlite3.connect(store)) as conn:
                self.assertEqual(conn.execute("SELECT count(*) FROM events").fetchone()[0],1)
                self.assertEqual(conn.execute("SELECT count(*) FROM pending").fetchone()[0],0)
            firing=client.post(url,json=dict(body,delivery_id="firing01",native={"name":"CPU","status":"firing"}),headers=headers)
            self.assertEqual(firing.status_code,202,firing.text)
            self.assertRegex(firing.json()["batch"],r"^[a-f0-9]{64}$")
            with closing(sqlite3.connect(store)) as conn:
                self.assertEqual(conn.execute("SELECT count(*) FROM events").fetchone()[0],2)
                self.assertEqual(conn.execute("SELECT count(*) FROM pending").fetchone()[0],1)

    def test_http_lifecycle_v2(self):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        from keep_atomic_queue import migrate_lifecycle,reconstruct_lifecycle
        from keep_replay import lifecycle_identity
        from portal.keep_ingress_lab import build_router
        with tempfile.TemporaryDirectory() as directory:
            store=Path(directory)/"queue.db"
            initialize(store)
            migrate_lifecycle(store)
            scope=dict(tenant="KEEPLIFE",instance="prom01",ci="node01")
            app=FastAPI()
            app.include_router(build_router(**scope,domain="system",provider="prometheus",
                token="l"*48,store=store,clock=lambda:dt.datetime(2026,12,23,12,2,tzinfo=dt.timezone.utc),
                formatter=lambda n:dict(name=n["name"],status=n["status"],severity="critical")))
            client=TestClient(app)
            key=lifecycle_identity(**scope,provider_fingerprint="native123")
            for event,status,at,expected in (
                ("a","firing","2026-12-23T12:00:00Z","SOURCE_FIRING"),
                ("b","resolved","2026-12-23T12:01:00Z","SOURCE_RESOLVED"),
                ("c","firing","2026-12-23T12:02:00Z","SOURCE_FIRING")):
                body=dict(delivery_id=event,at=at,native=dict(name="CPU",status=status,fingerprint="native123"))
                response=client.post("/api/v1/lab/keep-ingress",json=body,headers={"Authorization":"Bearer "+"l"*48})
                self.assertEqual(response.status_code,202,response.text)
                snapshot=reconstruct_lifecycle(store,**scope,lifecycle_id=key)
                self.assertEqual(snapshot["state"],expected)
                self.assertFalse(snapshot["incident_closure_authorized"])

    def test_lifecycle_browser_authorization(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        from portal.keep_browser_api import build_router
        from keep_atomic_queue import migrate_lifecycle
        with tempfile.TemporaryDirectory() as directory:
            store=Path(directory)/"queue.db"
            initialize(store)
            migrate_lifecycle(store)
            app=FastAPI()
            app.include_router(build_router(tenant="KEEPLIFE",token="x"*48,lifecycle_store=store))
            client=TestClient(app)
            url="/api/portal/lab/keep/lifecycle/prom01/node01/"+"a"*64
            allowed=SimpleNamespace(tenant="KEEPLIFE")
            with patch("portal.keep_browser_api.check_permission",return_value=None):
                self.assertEqual(client.get(url).status_code,403)
            with patch("portal.keep_browser_api.check_permission",return_value=SimpleNamespace(tenant="OTHER")):
                self.assertEqual(client.get(url).status_code,403)
            with patch("portal.keep_browser_api.check_permission",side_effect=[allowed,None]):
                self.assertEqual(client.get(url).status_code,403)
            with patch("portal.keep_browser_api.check_permission",return_value=allowed):
                response=client.get(url)
                self.assertEqual(response.status_code,200,response.text)
                self.assertEqual(response.json()["state"],"UNKNOWN")
                self.assertFalse(response.json()["incident_closure_authorized"])
                self.assertEqual(response.headers["cache-control"],"no-store")
                self.assertEqual(client.get(url[:-64]+"invalid").status_code,400)
