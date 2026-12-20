import io
import unittest
from urllib.error import HTTPError
from d_845_restart import deny_missing, match


class Recovery(unittest.TestCase):
    def test_denial_only(self):
        def refused(code, body):
            def get(*args):
                raise HTTPError("url", code, "", {}, io.BytesIO(body))
            return get
        valid = b'{"error":"CONTEXT_UNVERIFIED","policy":"DENY"}'
        self.assertEqual(deny_missing(refused(503, valid), "", "run"), 503)
        for get in (lambda *_: {}, refused(500, valid), refused(503, b'{}')):
            with self.assertRaises(ValueError):
                deny_missing(get, "", "run")

    def test_foreign_or_missing_evidence(self):
        ev = [{"evidence_id": "EVD-" + str(i)*16, "payload_hash": "a"*64} for i in range(4)]
        report = dict(run_id="r", incident_id="i", evidence={e["evidence_id"]: e["payload_hash"] for e in ev})
        doc = dict(production_authorized=False, context=dict(policy="DENY", run_id="r", evidence=ev),
                   copilot=dict(operational_decision="DENY", run_id="r", incident_id="i",
                                analysis=dict(root_cause="UNKNOWN"), sources=ev))
        match(doc, report)
        for change in (dict(run_id="other"), dict(incident_id="other"), dict(sources=[]),
                       dict(sources=[dict(e, payload_hash="b"*64) for e in ev])):
            with self.assertRaises(ValueError):
                match(dict(doc, copilot=dict(doc["copilot"], **change)), report)
