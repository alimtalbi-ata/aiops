"""Exercise the actual collector and static operator rendering with inert Docker."""
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import importlib
from io import BytesIO
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

PROJECT = "v3-lab-test"
GAMMA = "a"*64
GRAFANA = "b"*64
GLPI = "c"*64
MATTERMOST = "e"*64
PROFILES = {"glpi":{"db":"glpi-db","glpi":"glpi"},
            "mattermost":{"db":"mattermost-db","mattermost":"mattermost","callback":"mattermost-callback"}}


class ConsoleStatus(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        (self.root / ("business-" + PROJECT + "-glpi")).mkdir()
        self.base = {"source_sha":"1"*40,"base_ready":True,
                     "modules":{"core":"HEALTHY","observability":"RUNNING_UNVERIFIED_HTTP","n8n":"NOT_ENABLED"},
                     "services":{n:{"id":cid,"state":"running","image_matches":True}
                                 for n,cid in (("gamma",GAMMA),("grafana",GRAFANA))}}
        self.live_ids = {"gamma":GAMMA,"grafana":GRAFANA}
        self.receipt = {"classification":"V3_GLPI_LAB_LIFECYCLE","operation":"status",
                        "project":PROJECT+"-glpi","url":"http://127.0.0.1:18081","http_verified":False,
                        "production_authorized":False,
                        "services":{n:{"id":cid,"state":"running","health":"healthy"}
                                    for n,cid in (("db","d"*64),("glpi",GLPI))}}
        self.bindings = {GAMMA:"127.0.0.1:18080",GRAFANA:"127.0.0.1:3000",GLPI:"127.0.0.1:18081"}
        self.daemons = iter(["daemon","daemon"])

    def docker(self,*args):
        if args[0]=="info":
            return next(self.daemons)
        if args[0]=="ps":
            if args[1]=="-aq":
                return ""
            return self.live_ids[args[-1].split("=")[-1]]
        if args[0]=="port":
            self.assertEqual(args[2],{GAMMA:"18080/tcp",GRAFANA:"3000/tcp",GLPI:"80/tcp",MATTERMOST:"8065/tcp"}[args[1]])
            data = self.bindings[args[1]]
            if isinstance(data,BaseException):
                raise data
            return data
        raise AssertionError(("unexpected Docker command", args))

    @contextmanager
    def collector(self):
        mocks = {"e17_lab_status":SimpleNamespace(status=lambda root,project:self.base,docker=self.docker),
                 "glpi_lab_lifecycle":SimpleNamespace(PROFILES=PROFILES)}
        with patch.dict(sys.modules,mocks):
            for name in ("enterprise_status","enterprise_status_html"):
                sys.modules.pop(name,None)
            m = importlib.import_module("enterprise_status")
            rend = importlib.import_module("enterprise_status_html")
            def child(argv,**kwargs):
                target = argv[-2]
                self.assertIn(target,PROFILES)
                self.assertEqual(argv[2:],["status",str(self.root),PROJECT,"--module",target,"--authorized-lab"])
                return json.dumps(self.receipt if target == "glpi" else self.mattermost)
            with patch.object(m.subprocess,"check_output",side_effect=child):
                yield m,rend

    def test_exact_native_binding_keeps_all_links_but_not_http_qualification(self):
        with self.collector() as (module,render):
            result = module.collect(self.root,PROJECT)
            page = render.render(result,"2026-12-10T23:22:00Z")
        self.assertEqual(set(result["consoles"]),{"gamma","grafana","glpi"})
        self.assertIn("http://127.0.0.1:18081",page)
        self.assertFalse(result["consoles"]["glpi"]["http_verified"])
        self.assertFalse(result["functional_qualification"])

    def test_wrong_business_binding_keeps_grafana_and_gamma_available(self):
        for port in ("127.0.0.1:18082","0.0.0.0:18081","127.0.0.1:18081\n[::]:18081","127.0.0.1:99999"):
            with self.subTest(port=port):
                self.bindings[GLPI] = port
                self.daemons = iter(["daemon","daemon"])
                with self.collector() as (m,r):
                    result = m.collect(self.root,PROJECT)
                    page = r.render(result,"2026-12-10T23:22:00Z")
                self.assertEqual(result["modules"]["glpi"]["state"],"UNVERIFIED")
                self.assertEqual(set(result["consoles"]),{"gamma","grafana"})
                self.assertNotIn("http://127.0.0.1:18081",page)

    def test_empty_business_and_missing_observability_port_are_isolated(self):
        self.receipt["services"] = {}
        self.bindings[GRAFANA] = subprocess.CalledProcessError(1,"docker port")
        with self.collector() as (m,_):
            result = m.collect(self.root,PROJECT)
        self.assertEqual(set(result["consoles"]),{"gamma"})
        self.assertEqual(result["modules"]["glpi"]["state"],"UNVERIFIED")
        self.assertEqual(result["modules"]["observability"]["state"],"UNVERIFIED")

    def test_replaced_console_never_inherits_the_verified_image(self):
        for name, unrelated, affected_module in (("gamma","grafana","core"),
                ("grafana","gamma","observability")):
            with self.subTest(name=name):
                self.daemons = iter(["daemon","daemon"])
                original = self.live_ids[name]
                self.live_ids[name] = "0"*64
                with self.collector() as (module,_):
                    result = module.collect(self.root,PROJECT)
                self.live_ids[name] = original
                self.assertEqual(set(result["consoles"]),{unrelated,"glpi"})
                self.assertEqual(result["modules"][affected_module]["state"],"UNVERIFIED")
                self.assertEqual(result["base_ready"],name != "gamma")

    def test_publisher_rejects_replaced_gamma_and_stale_or_future_snapshot(self):
        initial = datetime(2026,12,11,1,tzinfo=timezone.utc)
        variants = ((False,50,50,None),(True,50,50,'GAMMA changed'),
                    (False,12,301,'status expired'),(False,301,12,'status expired'),
                    (False,-1,12,'status expired'))
        for replacement, wall_s, elapsed_s, error in variants:
            with self.subTest(replacement=replacement, wall=wall_s, elapsed=elapsed_s):
                self.daemons = iter(["daemon","daemon","daemon"])
                with self.collector() as (module,_):
                    sys.modules.pop("enterprise_status_publish",None)
                    publisher = importlib.import_module("enterprise_status_publish")
                    self.addCleanup(sys.modules.pop,"enterprise_status_publish",None)
                    def docker(*args):
                        if args[0]=="ps":
                            return "0"*64 if replacement else GAMMA
                        if args[0]=="inspect":
                            self.assertEqual(args[-1],GAMMA)
                            return json.dumps([{"Id":GAMMA,"Config":{"Labels":{
                                "com.docker.compose.project":PROJECT,"com.docker.compose.service":"gamma"},
                                "User":"1000:1000","Env":["AIOPS_V3_GAMMA_ENTERPRISE_STATUS=1"]},
                                "State":{"Running":True},"HostConfig":{"ReadonlyRootfs":True},
                                "Mounts":[{"Destination":"/audit","Type":"volume","RW":True,"Name":"ga"}]}])
                        if args[0]=="volume":
                            return json.dumps([{"Labels":{"com.docker.compose.project":PROJECT,
                                "com.docker.compose.volume":"gamma-audit"}}])
                        return "daemon"
                    with patch.object(publisher,"docker",side_effect=docker), \
                         patch.object(publisher.subprocess,"run") as writer, \
                         patch.object(module, "datetime", SimpleNamespace(now=lambda tz:initial)), \
                         patch.object(module, "monotonic", return_value=100), \
                         patch.object(publisher, "datetime", SimpleNamespace(
                             now=lambda tz:initial + timedelta(seconds=wall_s))), \
                         patch.object(publisher, "monotonic", return_value=100 + elapsed_s):
                        if error:
                            with self.assertRaisesRegex(ValueError,error):
                                publisher.publish(self.root,PROJECT)
                            writer.assert_not_called()
                        else:
                            publisher.publish(self.root,PROJECT)
                            writer.assert_called_once()
                            command=writer.call_args.args[0]
                            self.assertIn(GAMMA,command)
                            public=json.loads(writer.call_args.kwargs["input"])
                            self.assertNotIn(GAMMA,json.dumps(public))
                            self.assertEqual(public["collected_at"],initial.isoformat())
                            self.assertEqual(public["consoles"]["gamma"]["url"],"http://127.0.0.1:18080")

    def test_writer_keeps_previous_private_snapshot_when_expiry_crosses_fsync(self):
        timestamp = datetime(2026,12,11,2,tzinfo=timezone.utc)
        path = self.root / "enterprise-status.json"
        raw = json.dumps({"collected_at":timestamp.isoformat()}).encode()
        with self.collector() as (_module,_render):
            sys.modules.pop("enterprise_status_publish",None)
            publisher = importlib.import_module("enterprise_status_publish")
            self.addCleanup(sys.modules.pop,"enterprise_status_publish",None)
            compile(publisher.WRITER,"published-writer","exec")
            body = {"SNAPSHOT_WINDOW":publisher.SNAPSHOT_MAX_SECONDS}
            exec(publisher.WRITER_BODY,body)
            for before, after in ((299,299),(299,301),(301,301)):
                with self.subTest(before=before,after=after):
                    path.write_bytes(b"previous")
                    clock = iter((before,after))
                    body["datetime"] = SimpleNamespace(fromisoformat=datetime.fromisoformat,
                        now=lambda tz:timestamp + timedelta(seconds=next(clock)))
                    with patch.object(body["sys"],"stdin",SimpleNamespace(buffer=BytesIO(raw))):
                        if after >= 300:
                            with self.assertRaisesRegex(SystemExit,"status expired inside GAMMA"):
                                body["_write_snapshot"](str(self.root),os.getuid())
                            self.assertEqual(path.read_bytes(),b"previous")
                        else:
                            body["_write_snapshot"](str(self.root),os.getuid())
                            self.assertEqual(path.read_bytes(),raw)
                            self.assertEqual(path.stat().st_mode & 0o777,0o600)
                    self.assertFalse(list(self.root.glob(".enterprise-status-*")))

    def test_daemon_change_refuses_whole_snapshot(self):
        self.daemons = iter(["daemon","foreign"])
        with self.collector() as (m,_),self.assertRaisesRegex(ValueError,"receiver daemon changed"):
            m.collect(self.root,PROJECT)

    def test_mattermost_binding_is_independent_of_glpi(self):
        (self.root / ("business-" + PROJECT + "-mattermost")).mkdir()
        self.mattermost = {**self.receipt,"classification":"V3_MATTERMOST_LAB_LIFECYCLE",
            "project":PROJECT+"-mattermost","url":"http://127.0.0.1:18082",
            "services":{n:{"id":cid,"state":"running","health":"healthy"}
                        for n,cid in (("db","d"*64),("mattermost",MATTERMOST),("callback","f"*64))}}
        self.bindings[GLPI] = "127.0.0.1:0"
        self.bindings[MATTERMOST] = "127.0.0.1:18082"
        with self.collector() as (module,_):
            result = module.collect(self.root,PROJECT)
        self.assertNotIn("glpi",result["consoles"])
        self.assertEqual(result["consoles"]["mattermost"]["url"],"http://127.0.0.1:18082")
        self.assertFalse(result["consoles"]["mattermost"]["http_verified"])
