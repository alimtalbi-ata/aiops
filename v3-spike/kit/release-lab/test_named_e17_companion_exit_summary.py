"""Bounded exit diagnostics, with synthetic Docker inspect projections."""
import json
import unittest
from unittest.mock import Mock

from named_e17_observability import companion_exit_summary


class CompanionExitSummaryTests(unittest.TestCase):
    def setUp(self):
        self.cid="a"*64
        self.image="sha256:"+"b"*64
        self.project="v3-e17-observability-ci"
        self.row={"Id":self.cid,"Image":self.image,
                  "Config":{"Labels":{"com.docker.compose.project":self.project,
                                      "com.docker.compose.service":"grafana"},
                            "Env":["SECRET=never-export"]},
                  "State":{"Status":"exited","ExitCode":137,"OOMKilled":True,"Error":"never-export"},
                  "Mounts":[{"Source":"never-export"}]}
        self.compose=Mock(return_value=self.cid.encode())
        self.docker=Mock(side_effect=lambda *args:json.dumps([self.row]).encode())

    def collect(self, **kw):
        return companion_exit_summary(self.docker,self.compose,"grafana",self.project,self.image,**kw)

    def test_baseline_identity_and_exit_oom(self):
        row=self.collect(known_id=self.cid)
        self.compose.assert_not_called()
        self.docker.assert_called_once_with("inspect","--type","container",self.cid)
        self.assertEqual((row["status"],row["exit_code"],row["oom_killed"]),("EXITED",137,True))
        self.assertFalse(row["production_authorized"])
        self.assertNotIn("never-export",json.dumps(row))

    def test_startup_exit_discovered_without_restarting(self):
        self.assertEqual(self.collect()["container_id"],self.cid)
        self.compose.assert_called_once_with("ps","-a","-q","grafana")

    def test_foreign_image_or_service_is_not_exported(self):
        for key,value in (("Image","foreign"),("service","prometheus")):
            with self.subTest(key=key):
                self.setUp()
                if key=="Image": self.row["Image"]=value
                else: self.row["Config"]["Labels"]["com.docker.compose.service"]=value
                self.assertEqual(self.collect(known_id=self.cid)["status"],"UNAVAILABLE")

    def test_missing_or_multiple_container_ids(self):
        for raw in (b"",self.cid.encode()+b"\n"+b"c"*64):
            self.compose.return_value=raw
            self.assertEqual(self.collect()["status"],"UNAVAILABLE")
        self.docker.assert_not_called()

    def test_inspect_failure_or_malformed_state(self):
        self.docker.side_effect=RuntimeError("never-export")
        self.assertEqual(self.collect(known_id=self.cid)["status"],"UNAVAILABLE")
        self.setUp()
        self.row["State"]["OOMKilled"]="true"
        self.assertEqual(self.collect()["status"],"UNAVAILABLE")


if __name__=="__main__":
    unittest.main()
