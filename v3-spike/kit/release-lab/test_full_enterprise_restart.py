"""Offline contract checks. No Docker or live database."""
import json
import unittest
from full_enterprise_restart import verify_restart


class RestartTest(unittest.TestCase):
    def setUp(self):
        self.ids = {r: {"container_id": r, "image_id": "img", "health": "healthy"}
                    for r in ["postgres"] + [str(i) for i in range(12)]}
        self.phase = "before"
        self.fault = None
        self.commands = []

    def run_compose(self, *args, timeout):
        self.commands.append(args)
        self.phase = "stopped" if args[0] == "stop" else "after"

    def docker(self, command, *args):
        if command == "info":
            return "other" if self.phase == "after" and self.fault == "daemon" else "lab"
        cid, = args
        active = self.phase != "stopped" or self.fault == "stop"
        fault = self.fault if self.phase == "after" else None
        return json.dumps([{"Id": cid, "Image": "other" if fault == "image" else "img",
            "State": {"Running": active, "Status": "running" if active else "exited",
                      "StartedAt": "before" if fault == "start" else self.phase,
                      "Health": {"Status": "starting" if fault == "health" else "healthy"}}}])

    def sql(self, query):
        self.assertIn("pg_postmaster_start_time()", query)
        rows = [{"id": n} for n in range(5)]
        if self.fault == "missing":
            rows = None
        if self.fault == "data" and self.phase == "after":
            rows[0]["id"] = 10
        return {"server": "before" if self.fault == "postgres" else self.phase, "rows": rows}

    def check_restart(self):
        return verify_restart(self.run_compose, self.sql, self.docker, self.ids, "lab")

    def test_roundtrip(self):
        result = self.check_restart()
        self.assertEqual(result["before_sha256"], result["after_sha256"])
        self.assertFalse(result["production_authorized"])
        self.assertFalse(result["backup_restore_qualified"])
        self.assertEqual(self.commands, [("stop",), ("up", "-d", "--no-recreate", "--no-build",
                          "--pull", "never", "--wait", "--wait-timeout", "300")])

    def test_missing_before_stop(self):
        self.fault = "missing"
        with self.assertRaises(ValueError):
            self.check_restart()
        self.assertFalse(self.commands)

    def test_fail_closed(self):
        for fault in ("data", "postgres", "health", "image", "daemon", "stop", "start"):
            with self.subTest(fault=fault):
                self.phase = "before"
                self.fault = fault
                with self.assertRaises(ValueError):
                    self.check_restart()
