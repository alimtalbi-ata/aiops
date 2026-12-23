import datetime as dt
import tempfile
import unittest
from pathlib import Path
from keep_adapter import normalize
from event_store import initialize, admit, read

class KeepAdmissionTests(unittest.TestCase):
    def test_persistent_replay_and_scope(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = str(Path(tmp) / "events.sqlite")
            initialize(path)
            now = dt.datetime(2026, 12, 23, 12, tzinfo=dt.timezone.utc)
            scope = dict(tenant="t1", instance="keep1", ci="disk1", domain="storage",
                         delivery_id="delivery1", at="2026-12-23T12:00:00Z")
            payload = dict(name="disk", status="firing", severity="critical")
            body = normalize(payload, **scope)
            def put(event, tenant="t1"):
                return admit(path, event, tenant=tenant, instance="keep1", now=now)
            self.assertEqual(put(body), "ACCEPT")
            self.assertEqual(put(body), "DUPLICATE")
            self.assertEqual(read(path, tenant="t1", instance="keep1", event="delivery1"), body)
            with self.assertRaises(PermissionError):
                put(body, "t2")
            with self.assertRaises(ValueError):
                put(normalize(dict(payload, status="resolved"), **scope))
            other = normalize(payload, **dict(scope, tenant="t2"))
            self.assertEqual(put(other, "t2"), "ACCEPT")
            resolved = normalize(dict(payload, status="resolved"), **dict(scope, delivery_id="delivery2"))
            self.assertEqual(put(resolved), "ACCEPT")

if __name__ == "__main__":
    unittest.main()
