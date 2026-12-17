import json
import unittest
from gamma_temporal_restore import admit, stopped, sha


class TemporalAdmission(unittest.TestCase):
    def test_digest_before_query(self):
        for db, body in (("other", b"x"), ("temporal", b"altered"), ("temporal_visibility", b"")):
            with self.assertRaisesRegex(ValueError, "backup digest"):
                admit(db, body, sha(b"x"), lambda *_: self.fail("unexpected database access"))

    def test_both_databases(self):
        for db in ("temporal", "temporal_visibility"):
            admit(db, b"x", sha(b"x"), lambda *_: b"0")
            with self.assertRaisesRegex(ValueError, "destination occupied"):
                admit(db, b"x", sha(b"x"), lambda *_: b"1")

    def test_writers(self):
        ids = {s:dict(container_id=s, image_id=s) for s in ("worker", "temporal")}
        def inspect(_, name):
            return json.dumps([dict(Id=name, Image=name, State=dict(Running=name==active, Status="exited"))])
        active = None
        stopped(inspect, ids)
        for active in ids:
            with self.assertRaisesRegex(ValueError, "writer still active"):
                stopped(inspect, ids)
