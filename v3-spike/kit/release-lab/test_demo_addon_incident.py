from copy import deepcopy
import json
from io import BytesIO
from urllib.error import HTTPError
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch, Mock

from demo_addon_incident import archive_inputs, filename, measure, verify_service, unavailable
from novashop_lab import collect

REF="redis@sha256:"+"a"*64
SOURCE="b"*40
ACTIVE="sha256:"+"c"*64
SID="v"*25

def fixture(count=1):
    return {"ID":SID,"Spec":{"Name":"novashop_redis","Labels":{"com.docker.stack.namespace":"novashop"},
        "TaskTemplate":{"ContainerSpec":{"Image":REF,"Env":[]}},
        "Mode":{"Replicated":{"Replicas":count}}}}

def observation(value,stamp):
    return collect("NOVASHOP_REDIS_DOWN",reader=lambda p,e,t:stamp-1 if e.startswith("min(timestamp") else value,clock=lambda:stamp)

def report():
    return {"source_sha":SOURCE,"active":ACTIVE,"production_authorized":False,"worker_executions":0,
        "action_owner":"DISPOSABLE_CI_FIXTURE","observation":observation(0,101),"before":observation(1,100),
        "after":observation(1,102),"catalog_http":200,"catalog_after_http":200,"order_during_http":201,
        "order_replay_http":200,"order_after_http":200}

def postgres_fixture(count=1):
    row=fixture(count)
    row["Spec"]["Name"]="novashop_postgres"
    row["Spec"]["TaskTemplate"]["ContainerSpec"]["Mounts"]=[
        {"Type":"volume","Source":"novashop_pgdata","Target":"/var/lib/postgresql/data"}]
    return row

def postgres_report():
    row=report()
    for stage in ("before","observation","after"):
        stamp=row[stage]["observed_at"]
        value=row[stage]["value"]
        row[stage]=collect("NOVASHOP_POSTGRES_DOWN",reader=lambda p,e,t:stamp-1 if e.startswith("min(timestamp") else value,clock=lambda:stamp)
    media=[{"key":str(i),"sha256":str(i)*64,"status":200} for i in range(3)]
    order_error={"status":503,"detail":"Commande temporairement indisponible; réessayez avec la même clé"}
    old="11111111-1111-4111-8111-111111111111"
    new="22222222-2222-4222-8222-222222222222"
    row.update(catalog_during={"status":503,"detail":"Catalogue indisponible"},
        order_during=order_error,replay_during=order_error,new_order_after_http=201,new_replay_after_http=200,
        prior_order_id=old,restored_order_id=old,new_order_id=new,new_replay_id=new,
        media_before=deepcopy(media),media_during=deepcopy(media),media_after=deepcopy(media))
    return row

class IncidentProfileTests(unittest.TestCase):
    def test_exact_redis_service_identity_and_scope(self):
        base=fixture()
        verify_service(base,REF,1,profile="redis")
        verify_service(fixture(0),REF,0,base,"redis")
        for changed in ("image","id","spec","namespace"):
            row=fixture(0)
            if changed=="image": row["Spec"]["TaskTemplate"]["ContainerSpec"]["Image"]="redis:latest"
            if changed=="id": row["ID"]="x"*25
            if changed=="spec": row["Spec"]["TaskTemplate"]["ContainerSpec"]["Env"]=["unexpected"]
            if changed=="namespace": row["Spec"]["Labels"]["com.docker.stack.namespace"]="foreign"
            with self.assertRaises(ValueError): verify_service(row,REF,0,base,"redis")
        with self.assertRaises(ValueError): verify_service(base,REF,1,profile="s3")

    def test_archive_rejects_foreign_or_missing_business_proof(self):
        valid=report()
        self.assertEqual(archive_inputs(valid,{"active":ACTIVE},SOURCE,"redis")[0]["resource"],"novashop-redis")
        for key,val in (("order_during_http",503),("worker_executions",1),("production_authorized",True),
                        ("catalog_http",503),("active","foreign"),("order_after_http",201)):
            bad=dict(valid,**{key:val})
            with self.assertRaises(ValueError): archive_inputs(bad,{"active":ACTIVE},SOURCE,"redis")
        bad=deepcopy(valid);bad["after"]["observed_at"]=99
        with self.assertRaises(ValueError): archive_inputs(bad,{"active":ACTIVE},SOURCE,"redis")
        self.assertNotEqual(filename("s3","publish"),filename("redis","publish"))

    def test_postgres_volume_and_archive_contract(self):
        base=postgres_fixture()
        verify_service(base,REF,1,profile="postgres")
        verify_service(postgres_fixture(0),REF,0,base,"postgres")
        wrong=postgres_fixture()
        wrong["Spec"]["TaskTemplate"]["ContainerSpec"]["Mounts"][0]["Source"]="foreign"
        with self.assertRaises(ValueError): verify_service(wrong,REF,1,profile="postgres")
        report=postgres_report()
        self.assertEqual(archive_inputs(report,{"active":ACTIVE},SOURCE,"postgres")[0]["resource"],"novashop-postgres")
        for key,value in (("order_during",{"status":502}),("catalog_during",{"status":200}),
                          ("new_order_after_http",200),("restored_order_id","foreign"),
                          ("new_replay_id",report["prior_order_id"]),("media_during",[])):
            with self.assertRaises(ValueError): archive_inputs(dict(report,**{key:value}),{"active":ACTIVE},SOURCE,"postgres")
        bad=deepcopy(report);bad["media_during"][0]["sha256"]="f"*64
        with self.assertRaises(ValueError): archive_inputs(bad,{"active":ACTIVE},SOURCE,"postgres")
        self.assertEqual(len({filename(p,"readback") for p in ("redis","s3","postgres")}),3)

    def test_postgres_requires_api_error_and_rejects_successful_order(self):
        detail="Commande temporairement indisponible; réessayez avec la même clé"
        proxy=HTTPError("http://127.0.0.1:8080",503,"error",{},BytesIO(b"proxy error"))
        api=HTTPError("http://127.0.0.1:8080",503,"error",{"X-Instance":"api"},BytesIO(json.dumps({"detail":detail}).encode()))
        opener=Mock();opener.open.side_effect=[proxy,api]
        with patch("demo_addon_incident.build_opener",return_value=opener),patch("demo_addon_incident.time.sleep"):
            self.assertEqual(unavailable("/api/orders","fixture-key"),{"status":503,"detail":detail})
        opener.open.side_effect=None
        from unittest.mock import MagicMock
        response=MagicMock();response.__enter__.return_value.status=201
        opener.open.return_value=response
        with patch("demo_addon_incident.build_opener",return_value=opener):
            with self.assertRaisesRegex(ValueError,"successful order"): unavailable("/api/orders","fixture-key")

    def test_restoration_after_failed_probe(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)
            (path/"prepare.json").write_text(json.dumps({"active":ACTIVE,"images":{"redis":{"reference":REF}}}))
            (path/"runtime.json").write_text(json.dumps({"source_sha":SOURCE,"active":ACTIVE,"result":"PASS"}))
            redis=SimpleNamespace(wait_dependency=Mock(side_effect=[observation(1,100),RuntimeError("measurement failed")]),
                                  order=Mock(return_value={"body":{"id":"fixture"}}),catalog_probe=Mock())
            with patch.dict("sys.modules",{"novashop_redis_campaign":redis}), \
                 patch("demo_addon_incident.runtime.guard"),patch("demo_addon_incident.runtime.check_render"), \
                 patch("demo_addon_incident.runtime.tasks"),patch("demo_addon_incident.runtime.docker") as docker, \
                 patch("demo_addon_incident.service",side_effect=[fixture(),fixture(),fixture(0),fixture(0)]):
                with self.assertRaisesRegex(RuntimeError,"measurement failed"): measure(path,SOURCE,"redis")
                self.assertEqual([x.args[-1] for x in docker.call_args_list],[SID+"=0",SID+"=1"])
                self.assertFalse((path/"redis-observation.json").exists())

    def test_postgres_restores_after_failed_probe(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)
            (path/"prepare.json").write_text(json.dumps({"active":ACTIVE,"images":{"postgres":{"reference":REF}}}))
            (path/"runtime.json").write_text(json.dumps({"source_sha":SOURCE,"active":ACTIVE,"result":"PASS"}))
            redis=SimpleNamespace(order=Mock(return_value={"body":{"id":"fixture"}}),catalog_probe=Mock())
            media=SimpleNamespace(wait_media=Mock())
            with patch.dict("sys.modules",{"novashop_redis_campaign":redis,"novashop_s3_campaign":media}), \
                 patch("demo_addon_incident.runtime.guard"),patch("demo_addon_incident.runtime.check_render"), \
                 patch("demo_addon_incident.runtime.tasks"),patch("demo_addon_incident.runtime.docker") as docker, \
                 patch("demo_addon_incident.postgres_state",side_effect=[postgres_report()["before"],RuntimeError("measurement failed")]), \
                 patch("demo_addon_incident.service",side_effect=[postgres_fixture(),postgres_fixture(),postgres_fixture(0),postgres_fixture(0)]):
                with self.assertRaisesRegex(RuntimeError,"measurement failed"): measure(path,SOURCE,"postgres")
                self.assertEqual([x.args[-1] for x in docker.call_args_list],[SID+"=0",SID+"=1"])
                self.assertFalse((path/"postgres-observation.json").exists())

if __name__=="__main__": unittest.main()
