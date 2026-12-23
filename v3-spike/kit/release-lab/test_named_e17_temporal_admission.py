"""Reject incomplete named recovery evidence before touching Compose."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from e17_temporal_restore import prove
from named_e17_native_readback import digest

class NamedTemporalAdmission(unittest.TestCase):
    def test_reject_before_compose(self):
        p={"run_id":"RUN-A","comparison_run_id":"RUN-B","action_receipt_sha256":"a"*64,
           "history_events":5,"action_receipt":{"binding":{"receipt_id":"R","receipt_sha256":"b"*64}}}
        app={"result":"PASS","writers_stopped":True,"source_stopped":True,"source_sha":"source",
             "classification":"V3_NAMED_E17_APPLICATION_PG_RESTORE",
             "named_readback":{"run_id":"RUN-A","comparison_run_id":"RUN-B"},
             "production_authorized":False,"atomic_multistore_recovery":False,
             "distinct_volume":True,"wrong_digest_refused":True,"overwrite_refused":True}
        native={"classification":"V3_E17_TEMPORAL_NATIVE_READBACK","activity_attempt":1,
                "raw_payload_exported":False,"events":[],"event_projection_sha256":digest([]),
                "history_events":5,"workflow_id":"RUN-A","action_receipt_sha256":"a"*64,
                "production_authorized":False}
        for field in ("distinct_volume","wrong_digest_refused","overwrite_refused","production_authorized","atomic_multistore_recovery"):
            with self.subTest(field=field), tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp)
                bad=dict(app);bad[field]=not bad[field]
                (root/"named-e17-application-pg-restore.json").write_text(json.dumps(bad))
                compose=Mock()
                with patch("named_e17_recovery_gate.admit"), patch("named_e17_recovery_gate.admit_daemon"), patch("named_e17_native_readback.pins",return_value=p):
                    with self.assertRaisesRegex(Exception,"foreign named recovery evidence"):
                        prove(Mock(),compose,root,{"source_sha":"source"},"project",b"",b"",json.dumps(native).encode(),
                              named_context={"cold":{},"episode":{},"report":{}})
                compose.assert_not_called()

        for field,value in (("classification","FOREIGN"),("activity_attempt",2),
                            ("raw_payload_exported",True),("event_projection_sha256","bad"),
                            ("history_events",6)):
            with self.subTest(native_field=field), tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp)
                (root/"named-e17-application-pg-restore.json").write_text(json.dumps(app))
                bad=dict(native);bad[field]=value
                compose=Mock()
                with patch("named_e17_recovery_gate.admit"), patch("named_e17_recovery_gate.admit_daemon"), patch("named_e17_native_readback.pins",return_value=p):
                    with self.assertRaisesRegex(Exception,"foreign named recovery evidence"):
                        prove(Mock(),compose,root,{"source_sha":"source"},"project",b"",b"",json.dumps(bad).encode(),
                              named_context={"cold":{},"episode":{},"report":{}})
                compose.assert_not_called()
