"""Exercise the actual collector and static operator rendering with inert Docker."""
from contextlib import contextmanager
import importlib
import json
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
