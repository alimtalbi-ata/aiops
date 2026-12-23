import unittest
from keep_adapter import normalize_with_evidence
from keep_demo_bridge import project_batch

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
