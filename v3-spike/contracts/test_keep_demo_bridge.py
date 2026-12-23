import unittest
from keep_adapter import normalize_with_evidence
from keep_demo_bridge import project_batch, observe_resolution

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

class ResolutionTests(unittest.TestCase):
    def test_resolution_replay_and_scope(self):
        for provider in ("prometheus","grafana","zabbix"):
            with self.subTest(provider=provider):
                env,raw,instance=delivery(instance=provider,status="resolved")
                observed=observe_resolution(env,raw,tenant="lab",instance=instance)
                self.assertEqual(observed,observe_resolution(env,raw,tenant="lab",instance=instance))
                self.assertEqual(observed["state"],"SOURCE_RESOLVED")
                self.assertEqual(observed["incident_state"],"UNKNOWN")
                self.assertEqual(observed["digest"],env["digest"])
                self.assertFalse(observed["production_authorized"])
                self.assertFalse(observed["incident_closure_authorized"])
                for tenant,source in (("other",instance),("lab","other")):
                    with self.assertRaises(PermissionError):
                        observe_resolution(env,raw,tenant=tenant,instance=source)

    def test_resolution_rejects_nonresolved_and_tampered(self):
        import hashlib
        for status in ("firing","acknowledged","suppressed","pending","maintenance"):
            env,raw,instance=delivery(status=status)
            with self.assertRaises(ValueError):
                observe_resolution(env,raw,tenant="lab",instance=instance)
        env,raw,instance=delivery(status="resolved")
        with self.assertRaises(ValueError):
            observe_resolution(env,raw+b" ",tenant="lab",instance=instance)
        altered=raw+b" "
        with self.assertRaises(ValueError):
            observe_resolution(dict(env,digest=hashlib.sha256(altered).hexdigest()),altered,tenant="lab",instance=instance)
