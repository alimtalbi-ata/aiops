from copy import deepcopy
import json
from io import BytesIO
from urllib.error import HTTPError, URLError
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch, Mock

from demo_addon_incident import incident_smoke, recovery_phases, archive_inputs, filename, measure, verify_service, unavailable, gateway_probe, GATEWAY_PATHS, GATEWAY_UPSTREAMS, API_DEPENDENCIES, api_task_ids, S3_DIRECT, S3_DELAYED, LATENCY_DEPENDENCIES, verify_endpoint, update_endpoint, catalogue_load, LOAD_WORKERS, LOAD_RATE, LOAD_SECONDS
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

class RecoveryTest(unittest.TestCase):
    def test_business_probes_at_incident(self):
        healthy={"catalog":200,"order_replay":200}
        self.assertEqual(incident_smoke(report(),"redis"),healthy)
        self.assertEqual(incident_smoke({"catalog_http":200,"order_during_http":200},"s3"),healthy)
        for profile in ("api","api_load","s3_latency"):
            self.assertEqual(incident_smoke({"catalog_during_http":200,"order_replay_during_http":200,
                "order_during_http":201},profile),healthy)
        self.assertEqual(incident_smoke({"catalog_during":{"status":503},"replay_during":{"status":503},
            "order_after_http":200},"postgres"),{"catalog":503,"order_replay":503})
        for failure in ("TIMEOUT","CONNECTION"):
            probes={"/api/catalog":{"status":None,"transport":failure},"/api/orders":{"status":502,"transport":None}}
            self.assertEqual(incident_smoke({"gateway_down":probes},"nginx"),{"catalog":failure,"order_replay":502})

    def test_replay(self):
        phases=recovery_phases(report(),"redis")
        self.assertEqual([(x["observed_at"],x["value"]) for x in phases],[(100,1),(101,0),(102,1)])

    def test_invalid_recovery(self):
        for change in ({"value":0},{"oldest_sample_at":70},{"production_authorized":True},
                       {"scenario_id":"NOVASHOP_S3_DOWN"},{"threshold":0},{"observed_at":101},
                       {"value":float("nan")},{"triggered":True}):
            row=report()
            row["after"].update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                recovery_phases(row,"redis")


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

def gateway_fixture(count=2):
    row=fixture(count)
    row["Spec"]["Name"]="novashop_nginx"
    return row

def gateway_report():
    row=postgres_report()
    phases={}
    for stage,slot in (("before","before"),("during","observation"),("after","after")):
        stamp=row[slot]["observed_at"]
        value=row[slot]["value"]
        row[slot]=collect("NOVASHOP_GATEWAY_DOWN",reader=lambda p,e,t:stamp-1 if e.startswith("min(timestamp") else value,clock=lambda:stamp)
        phases[stage]={scenario:collect(scenario,reader=lambda p,e,t:stamp-1 if e.startswith("min(timestamp") else expected,clock=lambda:stamp)
                       for scenario,(_,expected,_) in GATEWAY_UPSTREAMS.items()}
    for stage in ("media_before","media_after"):
        for item,path in zip(row[stage],GATEWAY_PATHS[2:]): item["key"]=path.removeprefix("/api/media/")
    row.update(upstreams=phases,gateway_down={path:{"status":None,"transport":"CONNECTION"} for path in GATEWAY_PATHS})
    return row

def api_fixture(count=2):
    row=fixture(count)
    row["Spec"]["Name"]="novashop_api"
    return row

def api_report():
    row=gateway_report()
    phases={}
    for stage,slot,value in (("before","before",2),("during","observation",1),("after","after",2)):
        stamp=row[slot]["observed_at"]
        row[slot]=collect("NOVASHOP_API_LOSS",reader=lambda p,e,t:stamp-1 if e.startswith("min(timestamp") else value,clock=lambda:stamp)
        phases[stage]={scenario:collect(scenario,reader=lambda p,e,t:stamp-1 if e.startswith("min(timestamp") else expected,clock=lambda:stamp)
                       for scenario,(_,expected,_) in API_DEPENDENCIES.items()}
    row.update(upstreams=phases,task_ids={"before":["a"*25,"b"*25],"during":["a"*25],"after":["a"*25,"c"*25]},
               catalog_during_http=200,order_replay_during_http=200,media_during=deepcopy(row["media_before"]))
    return row

def latency_fixture(endpoint=S3_DIRECT):
    row=api_fixture()
    row["Spec"]["TaskTemplate"]["ContainerSpec"]["Env"]=["S3_ENDPOINT="+endpoint,"OTHER=unchanged"]
    return row

def latency_report():
    row=api_report()
    phases={}
    for stage,slot,value in (("before","before",0.05),("during","observation",0.8),("after","after",0.04)):
        stamp=row[slot]["observed_at"]
        row[slot]=collect("NOVASHOP_S3_LATENCY",reader=lambda p,e,t:stamp-1 if e.startswith("min(timestamp") else value,clock=lambda:stamp)
        phases[stage]={scenario:collect(scenario,reader=lambda p,e,t:stamp-1 if e.startswith("min(timestamp") else expected,clock=lambda:stamp)
                       for scenario,(_,expected,_) in LATENCY_DEPENDENCIES.items()}
    row.update(upstreams=phases,task_ids={"before":["a"*25,"b"*25],"during":["c"*25,"d"*25],"after":["e"*25,"f"*25]},
               endpoints={"before":S3_DIRECT,"during":S3_DELAYED,"after":S3_DIRECT})
    for stage,value in (("media_before",50),("media_during",850),("media_after",40)):
        for item in row[stage]: item["latency_ms"]=value
    return row

def api_load_report():
    row=latency_report()
    phases={}
    for stage,slot,value,stamp in (("before","before",1,100),("during","observation",55,160),("after","after",2,220)):
        row[slot]=collect("NOVASHOP_HIGH_LOAD",reader=lambda p,e,t:stamp-1 if e.startswith("min(timestamp") else value,clock=lambda:stamp)
        phases[stage]={scenario:collect(scenario,reader=lambda p,e,t:stamp-1 if e.startswith("min(timestamp") else expected,clock=lambda:stamp)
                       for scenario,(_,expected,_) in LATENCY_DEPENDENCIES.items()}
    row.update(upstreams=phases,task_ids={k:["a"*25,"b"*25] for k in phases},
        traffic={"workers":LOAD_WORKERS,"target_rps":LOAD_RATE,"max_seconds":LOAD_SECONDS,
                 "elapsed_seconds":60,"started_at":100.5,"stopped_at":160.5,"attempted":3300,"succeeded":3300})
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

    def test_gateway_requires_two_replicas_and_all_independent_evidence(self):
        base=gateway_fixture()
        verify_service(base,REF,2,profile="nginx")
        verify_service(gateway_fixture(0),REF,0,base,"nginx")
        with self.assertRaises(ValueError): verify_service(gateway_fixture(1),REF,1,base,"nginx")
        row=gateway_report()
        self.assertEqual(archive_inputs(row,{"active":ACTIVE},SOURCE,"nginx")[0]["resource"],"novashop-nginx")
        for stage,scenario in (("during","NOVASHOP_API_LOSS"),("before","NOVASHOP_POSTGRES_DOWN"),("after","NOVASHOP_S3_DOWN")):
            bad=deepcopy(row);bad["upstreams"][stage][scenario]["triggered"]=True
            with self.assertRaises(ValueError): archive_inputs(bad,{"active":ACTIVE},SOURCE,"nginx")
        bad=deepcopy(row);bad["gateway_down"]["/api/catalog"]={"status":200,"transport":None}
        with self.assertRaises(ValueError): archive_inputs(bad,{"active":ACTIVE},SOURCE,"nginx")
        bad=deepcopy(row);del bad["gateway_down"][GATEWAY_PATHS[-1]]
        with self.assertRaises(ValueError): archive_inputs(bad,{"active":ACTIVE},SOURCE,"nginx")
        bad=deepcopy(row);bad["upstreams"]["during"]["NOVASHOP_API_LOSS"]["observed_at"]+=100
        with self.assertRaises(ValueError): archive_inputs(bad,{"active":ACTIVE},SOURCE,"nginx")

    def test_gateway_distinguishes_transport_from_application(self):
        opener=Mock()
        opener.open.side_effect=URLError(ConnectionRefusedError())
        with patch("demo_addon_incident.build_opener",return_value=opener):
            self.assertEqual(gateway_probe("/api/catalog"),{"status":None,"transport":"CONNECTION"})
        opener.open.side_effect=HTTPError("http://127.0.0.1:8080",503,"error",{"X-Instance":"api"},BytesIO(b""))
        with patch("demo_addon_incident.build_opener",return_value=opener):
            with self.assertRaisesRegex(ValueError,"application response"): gateway_probe("/api/catalog")
        opener.open.side_effect=HTTPError("http://127.0.0.1:8080",503,"error",{"Content-Type":"application/json"},BytesIO(b"{}"))
        with patch("demo_addon_incident.build_opener",return_value=opener):
            with self.assertRaisesRegex(ValueError,"application response"): gateway_probe(GATEWAY_PATHS[2])
        opener.open.side_effect=HTTPError("http://127.0.0.1:8080",502,"error",{"Content-Type":"text/html"},BytesIO(b""))
        with patch("demo_addon_incident.build_opener",return_value=opener):
            self.assertEqual(gateway_probe("/api/orders","fixture-key"),{"status":502,"transport":None})
        with self.assertRaises(ValueError): gateway_probe("/foreign")

    def test_gateway_restores_two_replicas_after_failed_probe(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)
            (path/"prepare.json").write_text(json.dumps({"active":ACTIVE,"images":{"nginx":{"reference":REF}}}))
            (path/"runtime.json").write_text(json.dumps({"source_sha":SOURCE,"active":ACTIVE,"result":"PASS"}))
            redis=SimpleNamespace(order=Mock(return_value={"body":{"id":"fixture"}}),catalog_probe=Mock())
            media=SimpleNamespace(wait_media=Mock())
            row=gateway_report()
            with patch.dict("sys.modules",{"novashop_redis_campaign":redis,"novashop_s3_campaign":media}), \
                 patch("demo_addon_incident.runtime.guard"),patch("demo_addon_incident.runtime.check_render"), \
                 patch("demo_addon_incident.runtime.tasks"),patch("demo_addon_incident.runtime.docker") as docker, \
                 patch("demo_addon_incident.gateway_state",side_effect=[(row["before"],row["upstreams"]["before"]),RuntimeError("measurement failed")]), \
                 patch("demo_addon_incident.service",side_effect=[gateway_fixture(),gateway_fixture(),gateway_fixture(0),gateway_fixture(0)]):
                with self.assertRaisesRegex(RuntimeError,"measurement failed"): measure(path,SOURCE,"nginx")
                self.assertEqual([x.args[-1] for x in docker.call_args_list],[SID+"=0",SID+"=2"])
                self.assertFalse((path/"nginx-observation.json").exists())

    def test_api_loss_preserves_survivor_and_requires_actual_continuity(self):
        base=api_fixture()
        verify_service(base,REF,2,profile="api")
        verify_service(api_fixture(1),REF,1,base,"api")
        with self.assertRaises(ValueError): verify_service(api_fixture(0),REF,0,base,"api")
        row=api_report()
        self.assertEqual(archive_inputs(row,{"active":ACTIVE},SOURCE,"api")[0]["resource"],"novashop-api")
        for stage,ids in (("during",["c"*25]),("after",["a"*25,"b"*25]),("after",["b"*25,"c"*25])):
            bad=deepcopy(row);bad["task_ids"][stage]=ids
            with self.assertRaises(ValueError): archive_inputs(bad,{"active":ACTIVE},SOURCE,"api")
        for key,val in (("catalog_during_http",503),("order_during_http",503),("media_during",[])):
            with self.assertRaises(ValueError): archive_inputs(dict(row,**{key:val}),{"active":ACTIVE},SOURCE,"api")
        bad=deepcopy(row);bad["upstreams"]["during"]["NOVASHOP_GATEWAY_DOWN"]["triggered"]=True
        with self.assertRaises(ValueError): archive_inputs(bad,{"active":ACTIVE},SOURCE,"api")
        bad=deepcopy(row);bad["observation"]["value"]=0
        with self.assertRaises(ValueError): archive_inputs(bad,{"active":ACTIVE},SOURCE,"api")

    def test_actual_api_task_identity_rejects_foreign_container(self):
        task="a"*25
        engine="sha256:"+"e"*64
        expected={"engine_image_id":engine,"reference":REF}
        row={"ID":task,"ServiceID":SID,"Status":{"State":"running","ContainerStatus":{"ContainerID":"container"}}}
        container={"State":{"Running":True},"Image":engine,"Config":{"Image":REF,"Labels":{"com.docker.swarm.service.name":"novashop_api"}}}
        with patch("demo_addon_incident.runtime.docker",side_effect=[task,json.dumps([row]),json.dumps([container])]):
            self.assertEqual(api_task_ids(expected,1,SID),[task])
        container["Image"]="foreign"
        with patch("demo_addon_incident.runtime.docker",side_effect=[task,json.dumps([row]),json.dumps([container])]):
            with self.assertRaisesRegex(ValueError,"image identity"): api_task_ids(expected,1,SID)

    def test_api_restores_two_replicas_after_failed_probe(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)
            (path/"prepare.json").write_text(json.dumps({"active":ACTIVE,"images":{"api":{"reference":REF}}}))
            (path/"runtime.json").write_text(json.dumps({"source_sha":SOURCE,"active":ACTIVE,"result":"PASS"}))
            redis=SimpleNamespace(order=Mock(return_value={"body":{"id":"fixture"}}),catalog_probe=Mock())
            media=SimpleNamespace(wait_media=Mock())
            row=api_report()
            with patch.dict("sys.modules",{"novashop_redis_campaign":redis,"novashop_s3_campaign":media}), \
                 patch("demo_addon_incident.runtime.guard"),patch("demo_addon_incident.runtime.check_render"), \
                 patch("demo_addon_incident.runtime.tasks"),patch("demo_addon_incident.runtime.docker") as docker, \
                 patch("demo_addon_incident.api_state",side_effect=[(row["before"],row["upstreams"]["before"],row["task_ids"]["before"]),RuntimeError("measurement failed")]), \
                 patch("demo_addon_incident.service",side_effect=[api_fixture(),api_fixture(),api_fixture(1),api_fixture(1)]):
                with self.assertRaisesRegex(RuntimeError,"measurement failed"): measure(path,SOURCE,"api")
                self.assertEqual([x.args[-1] for x in docker.call_args_list],[SID+"=1",SID+"=2"])
                self.assertFalse((path/"api-observation.json").exists())

    def test_latency_endpoint_only_and_archive(self):
        base=latency_fixture()
        delayed=latency_fixture(S3_DELAYED)
        verify_endpoint(delayed,base,REF,S3_DELAYED)
        delayed["Spec"]["TaskTemplate"]["ContainerSpec"]["Env"].reverse()
        verify_endpoint(delayed,base,REF,S3_DELAYED)
        for value in ("OTHER=foreign","S3_ENDPOINT=http://foreign:8333"):
            bad=deepcopy(delayed)
            bad["Spec"]["TaskTemplate"]["ContainerSpec"]["Env"].append(value)
            with self.assertRaises(ValueError): verify_endpoint(bad,base,REF,S3_DELAYED)
        bad=deepcopy(delayed);bad["Spec"]["TaskTemplate"]["ContainerSpec"]["Image"]="foreign"
        with self.assertRaises(ValueError): verify_endpoint(bad,base,REF,S3_DELAYED)
        with patch("demo_addon_incident.service",side_effect=[base,delayed]),patch("demo_addon_incident.runtime.docker") as docker:
            update_endpoint(base,REF,S3_DIRECT,S3_DELAYED)
            docker.assert_called_once_with("service","update","--detach=false","--env-add","S3_ENDPOINT="+S3_DELAYED,SID,timeout=240)
        row=latency_report()
        self.assertEqual(archive_inputs(row,{"active":ACTIVE},SOURCE,"s3_latency")[0]["resource"],"novashop-s3")
        for stage,lat in (("media_before",800),("media_during",500),("media_after",800)):
            bad=deepcopy(row);bad[stage][0]["latency_ms"]=lat
            with self.assertRaises(ValueError): archive_inputs(bad,{"active":ACTIVE},SOURCE,"s3_latency")
        bad=deepcopy(row);bad["upstreams"]["during"]["NOVASHOP_S3_DOWN"]["triggered"]=True
        with self.assertRaises(ValueError): archive_inputs(bad,{"active":ACTIVE},SOURCE,"s3_latency")
        bad=deepcopy(row);bad["endpoints"]["after"]=S3_DELAYED
        with self.assertRaises(ValueError): archive_inputs(bad,{"active":ACTIVE},SOURCE,"s3_latency")
        bad=deepcopy(row);bad["task_ids"]["after"]=bad["task_ids"]["during"]
        with self.assertRaises(ValueError): archive_inputs(bad,{"active":ACTIVE},SOURCE,"s3_latency")

    def test_s3_latency_restores_endpoint_after_failed_probe(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)
            (path/"prepare.json").write_text(json.dumps({"active":ACTIVE,"images":{"api":{"reference":REF}}}))
            (path/"runtime.json").write_text(json.dumps({"source_sha":SOURCE,"active":ACTIVE,"result":"PASS"}))
            redis=SimpleNamespace(order=Mock(return_value={"body":{"id":"fixture"}}),catalog_probe=Mock())
            media=SimpleNamespace(wait_media=Mock())
            row=latency_report();base=latency_fixture()
            with patch.dict("sys.modules",{"novashop_redis_campaign":redis,"novashop_s3_campaign":media}), \
                 patch("demo_addon_incident.runtime.guard"),patch("demo_addon_incident.runtime.check_render"), \
                 patch("demo_addon_incident.runtime.tasks"),patch("demo_addon_incident.verify_latency_proxy"), \
                 patch("demo_addon_incident.update_endpoint") as update, \
                 patch("demo_addon_incident.latency_state",side_effect=[(row["before"],row["upstreams"]["before"],row["task_ids"]["before"]),RuntimeError("measurement failed")]), \
                 patch("demo_addon_incident.service",side_effect=[base,latency_fixture(S3_DELAYED)]):
                with self.assertRaisesRegex(RuntimeError,"measurement failed"): measure(path,SOURCE,"s3_latency")
                self.assertEqual([x.args[-2:] for x in update.call_args_list],[(S3_DIRECT,S3_DELAYED),(S3_DELAYED,S3_DIRECT)])
                self.assertFalse((path/"s3_latency-observation.json").exists())

    def test_api_load_archive_refuses_unmeasured_or_unbounded_traffic(self):
        row=api_load_report()
        self.assertEqual(archive_inputs(row,{"active":ACTIVE},SOURCE,"api_load")[0]["resource"],"novashop-api")
        for key,value in (("attempted",6000),("succeeded",1000),("workers",50),("elapsed_seconds",120),("stopped_at",100)):
            bad=deepcopy(row);bad["traffic"][key]=value
            with self.assertRaises(ValueError): archive_inputs(bad,{"active":ACTIVE},SOURCE,"api_load")
        bad=deepcopy(row);bad["after"]["value"]=20
        with self.assertRaises(ValueError): archive_inputs(bad,{"active":ACTIVE},SOURCE,"api_load")
        bad=deepcopy(row);bad["task_ids"]["after"]=["a"*25,"c"*25]
        with self.assertRaises(ValueError): archive_inputs(bad,{"active":ACTIVE},SOURCE,"api_load")
        bad=deepcopy(row);bad["upstreams"]["during"]["NOVASHOP_GATEWAY_DOWN"]["triggered"]=True
        with self.assertRaises(ValueError): archive_inputs(bad,{"active":ACTIVE},SOURCE,"api_load")

    def test_api_load_stops_on_measurement_failure(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)
            (path/"prepare.json").write_text(json.dumps({"active":ACTIVE,"images":{"api":{"reference":REF}}}))
            (path/"runtime.json").write_text(json.dumps({"source_sha":SOURCE,"active":ACTIVE,"result":"PASS"}))
            redis=SimpleNamespace(order=Mock(return_value={"body":{"id":"fixture"}}),catalog_probe=Mock())
            media=SimpleNamespace(wait_media=Mock())
            row=api_load_report()
            def worker(stop,*args):
                self.assertTrue(stop.wait(5))
                return {"attempted":0,"succeeded":0}
            with patch.dict("sys.modules",{"novashop_redis_campaign":redis,"novashop_s3_campaign":media}), \
                 patch("demo_addon_incident.runtime.guard"),patch("demo_addon_incident.runtime.check_render"), \
                 patch("demo_addon_incident.runtime.tasks"),patch("demo_addon_incident.runtime.docker") as docker, \
                 patch("demo_addon_incident.catalogue_load",side_effect=worker) as load, \
                 patch("demo_addon_incident.load_state",side_effect=[(row["before"],row["upstreams"]["before"],row["task_ids"]["before"]),RuntimeError("measurement failed")]), \
                 patch("demo_addon_incident.service",return_value=latency_fixture()):
                with self.assertRaisesRegex(RuntimeError,"measurement failed"): measure(path,SOURCE,"api_load")
                self.assertEqual(load.call_count,LOAD_WORKERS)
                docker.assert_not_called()
                self.assertFalse((path/"api_load-observation.json").exists())

    def test_catalogue_load_pre_stopped_never_calls_business_endpoint(self):
        import threading,time
        stop=threading.Event();stop.set()
        probe=Mock()
        with patch.dict("sys.modules",{"novashop_redis_campaign":SimpleNamespace(catalog_probe=probe)}):
            self.assertEqual(catalogue_load(stop,time.monotonic(),time.monotonic()+1,0),{"attempted":0,"succeeded":0})
        probe.assert_not_called()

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
