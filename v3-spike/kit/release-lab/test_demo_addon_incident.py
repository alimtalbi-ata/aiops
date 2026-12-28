from copy import deepcopy
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch, Mock

from demo_addon_incident import archive_inputs, filename, measure, verify_service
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

if __name__=="__main__": unittest.main()
